"""运行时解释器。

把 JSON 剧本变成一串"演出事件"（Event），交给渲染层（当前是 Ren'Py，未来可换）。
分离的好处：解释器不依赖任何具体引擎，可以脱离图形界面单测。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Callable

from .loader import Project, ScriptError
from .schema import GameState, Node, Position

# 条件表达式只允许白名单函数，避免 eval 的安全风险与复杂度
_SAFE_CALLS: dict[str, Callable[..., Any]] = {}


@dataclass
class Event:
    """一次演出事件。渲染层按 kind 分派。"""

    kind: str  # say / show / hide / move / bg / music / choice / set / ending / transition
    payload: dict[str, Any]


class Interpreter:
    """剧本解释器。

    用法:
        interp = Interpreter(project)
        for ev in interp.run_from(state):
            ...
    """

    def __init__(self, project: Project):
        self.p = project
        self._register_builtins()

    def _register_builtins(self) -> None:
        def affection(state: GameState, who: str = "") -> int:
            if who:
                return state.get_affection(who)
            return sum(state.affection.values())

        def flag(state: GameState, name: str) -> bool:
            return name in state.flags

        def var(state: GameState, name: str, default: Any = None) -> Any:
            return state.vars.get(name, default)

        _SAFE_CALLS["affection"] = affection
        _SAFE_CALLS["flag"] = flag
        _SAFE_CALLS["var"] = var

    # ---------- 条件求值 ----------

    def eval_condition(self, expr: str, state: GameState) -> bool:
        """求值条件表达式。

        支持的语法（刻意做得很小，避免变成一个编程语言）：
            affection >= 3
            affection("zhang_wei") >= 3
            flag("met_in_market")
            not flag("angry")
            var("day") == 2
        """
        if not expr:
            return True
        expr = expr.strip()
        try:
            py = self._to_python(expr)
            return bool(eval(py, {"__builtins__": {}}, {  # noqa: S307 - 白名单转换后求值
                "affection": lambda who="": _SAFE_CALLS["affection"](state, who),
                "flag": lambda name: _SAFE_CALLS["flag"](state, name),
                "var": lambda name, default=None: _SAFE_CALLS["var"](state, name, default),
            }))
        except Exception as exc:  # 表达式写错不应该让游戏崩，给出可读错误
            raise ScriptError(f"条件表达式求值失败: {expr} ({exc})") from exc

    def _to_python(self, expr: str) -> str:
        """把 DSL 风格的条件翻译成 Python 表达式。

        affection >= 3        -> affection() >= 3
        affection("x") >= 3   -> affection("x") >= 3
        flag("a")             -> flag("a")
        """
        # 裸 affection（无参）补上括号
        expr = re.sub(r"\baffection\b(?!\s*\()", "affection()", expr)
        return expr

    # ---------- 主循环 ----------

    def run_from(self, state: GameState, max_steps: int = 100_000) -> list[Event]:
        """从 state.current_node 开始执行，直到遇到 choice / ending / 断链。

        返回事件列表。遇到 choice 时停在一个特殊事件上等玩家输入。
        """
        events: list[Event] = []
        steps = 0

        while steps < max_steps:
            steps += 1
            node_id = state.current_node
            if not node_id:
                break
            if node_id not in self.p.node_index:
                raise ScriptError(f"剧本断链: 跳转到不存在的节点 '{node_id}'")

            node = self.p.node_index[node_id]
            state.history.append(node_id)

            outcome = self._execute(node, state, events)
            if outcome is not None:
                return events  # 需要外部输入（choice）或有终点

        raise ScriptError("剧本执行超过步数上限，可能存在死循环")

    def _execute(self, node: Node, state: GameState, events: list[Event]) -> str | None:
        """执行单个节点。返回非 None 表示需要外部决策。

        节点执行后自动推进到「顺序后继」，除非它自己指定了去向
        （jump / branch / choice / ending）。
        """
        nxt = self.p.successor_of(node.id)

        if node.kind == "say":
            if node.position:
                events.append(Event("move", {"char": node.speaker, "position": node.position.value}))
            voice = node.voice
            if voice is None and node.speaker in self.p.cast:
                voice = f"{node.speaker}/{node.expression or self.p.cast[node.speaker].default_expression}"
            events.append(
                Event(
                    "say",
                    {
                        "speaker": node.speaker,
                        "speaker_name": (
                            self.p.cast[node.speaker].name
                            if node.speaker in self.p.cast
                            else ""
                        ),
                        "text": node.text or "",
                        "dialect_note": node.dialect_note,
                        "voice": voice,
                        "expression": node.expression,
                    },
                )
            )
            state.current_node = nxt
            return None

        if node.kind == "set":
            self._apply_set(node, state)
            state.current_node = nxt
            return None

        if node.kind == "stage":
            events.append(self._stage_event(node))
            state.current_node = nxt
            return None

        if node.kind == "jump":
            state.current_node = node.target or ""
            return None

        if node.kind == "branch":
            if self.eval_condition(node.condition or "", state):
                state.current_node = node.target or ""
            else:
                state.current_node = node.fallback or ""
            return None

        if node.kind == "choice":
            available = [
                c for c in node.choices
                if not c.condition or self.eval_condition(c.condition, state)
            ]
            if not available:
                # 所有选项都被条件挡住 —— 剧情死角，必须报错而不是静默跳过
                raise ScriptError(f"节点 {node.id} 的所有选项条件均不满足，玩家无法继续")
            events.append(
                Event(
                    "choice",
                    {
                        "options": [
                            {"text": c.text, "target": c.target, "hint": c.hint} for c in available
                        ]
                    },
                )
            )
            state.current_node = node.id
            return "choice"

        if node.kind == "ending":
            state.seen_endings.add(node.id)
            events.append(
                Event(
                    "ending",
                    {
                        "id": node.id,
                        "title": node.text or "",
                        "text": node.var or "",
                    },
                )
            )
            state.current_node = node.id
            return "ending"

        if node.kind == "comment":
            state.current_node = nxt
            return None

        raise ScriptError(f"未知节点类型: {node.kind} (节点 {node.id})")

    def _apply_set(self, node: Node, state: GameState) -> None:
        """写入状态。

        变量命名规范（剧本里必须遵守）：
          affection.<角色id>   —— 好感度，整数增量
          flag.<名字>          —— 布尔标记
          <其他名字>            —— 普通变量，任意值
        不要写 "var.day" 这种带 var. 前缀的写法，会被当成普通变量名，
        导致 condition 里的 var("day") 取不到值。
        """
        if not node.var:
            return
        if node.var.startswith("affection."):
            char_id = node.var.split(".", 1)[1]
            delta = node.value if isinstance(node.value, int) else 0
            state.add_affection(char_id, delta)
        elif node.var.startswith("flag."):
            name = node.var.split(".", 1)[1]
            if node.value:
                state.flags.add(name)
            else:
                state.flags.discard(name)
        else:
            state.vars[node.var] = node.value

    def _stage_event(self, node: Node) -> Event:
        if node.action == "show":
            return Event(
                "show",
                {
                    "char": node.char,
                    "expression": node.expression
                    or (
                        self.p.cast[node.char].default_expression
                        if node.char in self.p.cast
                        else "normal"
                    ),
                    "position": node.position.value if node.position else Position.CENTER.value,
                },
            )
        if node.action == "hide":
            return Event("hide", {"char": node.char})
        if node.action == "move":
            return Event(
                "move",
                {"char": node.char, "position": node.position.value if node.position else None},
            )
        if node.action == "bg":
            return Event("bg", {"name": node.bg, "fade_out": node.fade_out})
        if node.action == "music":
            return Event("music", {"name": node.music})
        if node.action == "transition":
            return Event("transition", {"name": node.bg or "dissolve"})
        return Event("noop", {})

    # ---------- 玩家输入 ----------

    def choose(self, state: GameState, target: str) -> None:
        """玩家选了一个选项后调用，推进到目标节点。"""
        state.current_node = target
