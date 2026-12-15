"""Ren'Py 导出器：把 JSON 剧本编译成 Ren'Py .rpy 脚本。

为什么要有这一层（ADR-001）：
  编剧/美工用 JSON + Excel 工作（门槛低、协作顺），程序用 Ren'Py 落地（能上架 Steam、
  自带存档/成就/云同步/中文渲染）。这一层是两个世界之间唯一的桥。

改剧本不用碰 .rpy，重新跑一次 export 即可。
"""

from __future__ import annotations

import json
from pathlib import Path

from .loader import Project, ScriptError
from .schema import Node, Position

_RENPY_POSITION = {
    Position.FAR_LEFT: "far_left",
    Position.LEFT: "left",
    Position.NEAR_LEFT: "near_left",
    Position.CENTER: "center",
    Position.NEAR_RIGHT: "near_right",
    Position.RIGHT: "right",
    Position.FAR_RIGHT: "far_right",
}

# Ren'Py 的转场名
_RENPY_TRANSITION = {
    "none": "None",
    "fade": "fade",
    "dissolve": "dissolve",
    "pixelate": "vpixelate",
}


def export_project(project: Project, out_dir: str | Path) -> dict[str, int]:
    """导出整个项目。返回统计信息。"""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    counts = {
        "scenes": 0,
        "lines": 0,
        "choices": 0,
        "endings": 0,
    }

    for scene in project.scenes.values():
        rpy = _scene_to_rpy(project, scene)
        _lint_rpy(scene.id, rpy)
        (out_dir / f"{scene.id}.rpy").write_text(rpy, encoding="utf-8")
        counts["scenes"] += 1
        counts["lines"] += sum(1 for n in scene.nodes if n.kind == "say")
        counts["choices"] += sum(1 for n in scene.nodes if n.kind == "choice")
        counts["endings"] += sum(1 for n in scene.nodes if n.kind == "ending")

    _write_characters(project, out_dir)
    return counts


def _lint_rpy(scene_id: str, rpy: str) -> None:
    """导出后自检：抓出明显会让 Ren'Py 解析失败的写法。

    宁可在这里报错，也不要等打开发游戏看到一屏红色错误。
    """
    import re

    problems: list[str] = []
    # 形如 "xxxwith fade" / "xxxat center" —— 关键字与参数粘连
    pattern = re.compile(r"\b(with|at|as|behind|onlayer)\b")
    for lineno, line in enumerate(rpy.splitlines(), 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        for m in pattern.finditer(stripped):
            start = m.start()
            if start == 0:
                continue
            prev_char = stripped[start - 1]
            # 前一个字符是标识符字符，说明粘连了
            if prev_char.isalnum() or prev_char in "_.":
                problems.append(f"{scene_id}.rpy:{lineno} 关键字粘连: {stripped!r}")
                break

    if problems:
        raise ScriptError("导出的 Ren'Py 脚本存在语法问题:\n  " + "\n  ".join(problems))


def _scene_to_rpy(project: Project, scene) -> str:
    """单个场景转 Ren'Py。

    关键映射：
      node id       -> label（**每个节点一个 label**）
      say          -> 角色 speak + 方言注解
      choice       -> menu
      set          -> $ 赋值
      stage show   -> show char at pos
      jump/branch  -> jump

    为什么每个节点都要独立 label：
      Ren'Py 的 `jump` 只能跳到 label，不能跳到"某条语句"。
      早期版本只在场景级生成一个 label，导致导出的 30+ 个 jump 全部指向
      不存在的 label —— 游戏一启动就报 "label not found" 直接崩。
      现在每个节点一个 label，`jump` 目标与 JSON 的 target 一一对应，
      两边语义严格一致。

    顺序推进同样显式写成 jump，避免两边行为漂移。
    """
    lines: list[str] = [
        "# 由 tools/export.py 自动生成，请勿手改。",
        f"# 源文件: game_data/script/  场景: {scene.id}",
        "",
        "# 场景入口：跳到本场景的第一个节点",
        f"label {scene.id}:",
        f"    jump {scene.entry}" if scene.entry else "    return",
        "",
    ]

    for node in scene.nodes:
        lines.append(f"label {node.id}:")
        body = _node_to_rpy(project, node, indent=1)
        lines.extend(body)

        # 顺序后继：显式 jump，保证与 JSON 的执行顺序严格一致
        nxt = project.successor_of(node.id)
        if nxt and node.kind not in {"jump", "branch", "choice", "ending"}:
            lines.append(f"    jump {nxt}")
        lines.append("")

    return "\n".join(lines) + "\n"


def _node_to_rpy(project: Project, node: Node, indent: int) -> list[str]:
    pad = "    " * indent
    out: list[str] = []

    if node.kind == "comment":
        out.append(f"{pad}# {node.text or ''}")
        return out

    if node.kind == "say":
        speaker = node.speaker or "narrator"
        text = _esc(node.text or "")
        if speaker == "narrator":
            # 旁白不显示注解 —— 否则会被当成第二句台词，视觉上多出一行
            out.append(f'{pad}narrator "{text}"')
        elif node.dialect_note:
            # 有方言注解：走 say_with_note，由它在开关关闭时自动省略注解。
            # 不能写成两句独立 say —— 那样注解就无法被开关隐藏。
            # 用 u"..." 前缀保持中文可读（Ren'Py 源码是 UTF-8）
            out.append(
                f'{pad}$ say_with_note({speaker}, u"{text}", u"{_esc(node.dialect_note)}")'
            )
        else:
            out.append(f'{pad}{speaker} "{text}"')
        return out

    if node.kind == "choice":
        out.append(f"{pad}menu:")
        for c in node.choices:
            cond = f" if {_renpy_condition(c.condition)}" if c.condition else ""
            text = _esc(c.text)
            if c.hint:
                text = f"{text} [{_esc(c.hint)}]"
            out.append(f'{pad}    "{text}"{cond}:')
            out.append(f"{pad}        jump {c.target}")
        return out

    if node.kind == "set":
        if node.var and node.var.startswith("affection."):
            cid = node.var.split(".", 1)[1]
            val = node.value if isinstance(node.value, int) else 0
            out.append(f"{pad}$ affection_add({cid!r}, {val})")
        elif node.var and node.var.startswith("flag."):
            name = node.var.split(".", 1)[1]
            out.append(f"{pad}$ set_flag({name!r}, {bool(node.value)})")
        elif node.var:
            out.append(f"{pad}$ game_vars[{node.var!r}] = {node.value!r}")
        return out

    if node.kind == "stage":
        if node.action == "show":
            pos = _RENPY_POSITION.get(node.position or Position.CENTER, "center")
            expr = node.expression or (
                project.cast[node.char].default_expression if node.char in project.cast else "normal"
            )
            out.append(f"{pad}show {node.char} {expr} at {pos}")
        elif node.action == "hide":
            out.append(f"{pad}hide {node.char}")
        elif node.action == "move":
            pos = _RENPY_POSITION.get(node.position or Position.CENTER, "center")
            out.append(f"{pad}show {node.char} at {pos}")
        elif node.action == "bg":
            fade = " with fade" if node.fade_out else ""
            out.append(f"{pad}scene {node.bg}{fade}")
        elif node.action == "music":
            out.append(f"{pad}play music {node.music}")
        elif node.action == "transition":
            out.append(f"{pad}$ renpy.scene().config.transition = None")
        return out

    if node.kind == "jump":
        out.append(f"{pad}jump {node.target}")
        return out

    if node.kind == "branch":
        cond = _renpy_condition(node.condition or "")
        out.append(f"{pad}if {cond}:")
        out.append(f"{pad}    jump {node.target}")
        out.append(f"{pad}else:")
        out.append(f"{pad}    jump {node.fallback}")
        return out

    if node.kind == "ending":
        out.append(f"{pad}$ seen_ending({node.id!r})")
        out.append(f"{pad}call screen ending_screen")
        out.append(f"{pad}jump game_over")  # 跳回主菜单，由主控决定下一局
        return out

    return out


def _renpy_condition(expr: str) -> str:
    """把 DSL 条件翻译成 Ren'Py 表达式。"""
    if not expr:
        return "True"
    expr = expr.strip()
    expr = expr.replace("affection(", "affection_get(")
    expr = expr.replace("flag(", "flag_get(")
    expr = expr.replace("var(", "var_get(")
    # 裸 affection
    import re

    expr = re.sub(r"\baffection\b(?!\s*\()", "affection_total()", expr)
    return expr


def _esc(text: str) -> str:
    """转义 Ren'Py 字符串里的引号与换行。"""
    return text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def _write_characters(project: Project, out_dir: Path) -> None:
    """生成角色定义（Character）+ 表情（image）。"""
    lines = [
        "# 由 tools/export_renpy.py 自动生成",
        "",
        "define narrator = Character(None, what_style='narrator_text')",
        "",
    ]
    for m in project.cast.values():
        lines.append(
            f"define {m.id} = Character({m.name!r}, color={m.color!r}, "
            f"what_style='say_text', ctc='ctc')"
        )
    lines.append("")

    for (char_id, expr_name), e in project.expressions.items():
        lines.append(f"image {char_id} {expr_name} = \"images/{e.filename}\"")

    (out_dir / "characters.rpy").write_text("\n".join(lines) + "\n", encoding="utf-8")
