"""自动试玩：穷举所有路径，报告结局覆盖率与路线失衡。

这是整个工程里最值钱的一个工具。乙女游戏最容易翻车的地方是
"某条路线玩家根本走不到" —— 人工测试永远发现不了，因为要打通几十小时。
穷举试玩几分钟就能给出答案。

用法:
    tester = Playtester(project)
    report = tester.run()
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .interpreter import Interpreter
from .loader import Project, ScriptError
from .schema import GameState


@dataclass
class Report:
    total_paths: int = 0
    endings_reached: dict[str, int] = field(default_factory=dict)
    endings_total: int = 0
    unreachable_endings: list[str] = field(default_factory=list)
    route_choice_counts: dict[str, int] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    dead_ends: list[str] = field(default_factory=list)
    max_steps_hit: bool = False

    @property
    def coverage(self) -> float:
        if not self.endings_total:
            return 0.0
        return len(self.endings_reached) / self.endings_total


class Playtester:
    """穷举试玩器。

    策略：对每个场景入口，用 DFS 遍历所有选项组合，跟踪 (节点, 好感度签名, 旗标签名)
    三元组去重。状态相同则不再展开 —— 避免组合爆炸。
    """

    def __init__(self, project: Project, max_depth: int = 500):
        self.p = project
        self.interp = Interpreter(project)
        self.max_depth = max_depth

    def run(self) -> Report:
        report = Report(endings_total=len(self.p.all_endings()))

        for scene in self.p.scenes.values():
            if not scene.entry:
                continue
            state = GameState(current_node=scene.entry, current_scene=scene.id)
            self._explore(state, report, depth=0)

        all_ending_ids = {n.id for n in self.p.all_endings()}
        report.unreachable_endings = sorted(all_ending_ids - set(report.endings_reached))

        return report

    def _explore(self, state: GameState, report: Report, depth: int) -> None:
        if depth > self.max_depth:
            report.max_steps_hit = True
            return

        # 状态指纹：同样的节点 + 同样的数值状态 = 同样的未来，剪枝
        fingerprint = self._fingerprint(state)
        if fingerprint in getattr(self, "_visited", set()):
            return
        if not hasattr(self, "_visited"):
            self._visited = set()
        self._visited.add(fingerprint)

        try:
            events = self.interp.run_from(state)
        except ScriptError as exc:
            report.errors.append(f"路径断裂 @ {state.current_node}: {exc}")
            return

        for ev in events:
            if ev.kind == "choice":
                report.total_paths += 1
                for opt in ev.payload["options"]:
                    target = opt["target"]
                    report.route_choice_counts[target] = (
                        report.route_choice_counts.get(target, 0) + 1
                    )
                    child = self._clone(state)
                    child.current_node = target
                    self._explore(child, report, depth + 1)
                return

            if ev.kind == "ending":
                report.endings_reached[ev.payload["id"]] = (
                    report.endings_reached.get(ev.payload["id"], 0) + 1
                )
                return

        # 没遇到 choice 也没遇到 ending —— 走到底了但没有结局，标记为死路
        if state.current_node and state.current_node in self.p.node_index:
            node = self.p.node_index[state.current_node]
            if node.kind != "ending":
                report.dead_ends.append(state.current_node)

    def _fingerprint(self, state: GameState) -> tuple:
        aff = tuple(sorted(state.affection.items()))
        return (state.current_node, aff, tuple(sorted(state.flags)))

    def _clone(self, state: GameState) -> GameState:
        return GameState(
            current_node=state.current_node,
            current_scene=state.current_scene,
            affection=dict(state.affection),
            flags=set(state.flags),
            vars=dict(state.vars),
            seen_endings=set(state.seen_endings),
            history=list(state.history),
        )

    def print_report(self, report: Report) -> None:
        print("=" * 60)
        print("自动试玩报告")
        print("=" * 60)
        print(f"探索路径数: {report.total_paths}")
        print(f"结局覆盖: {len(report.endings_reached)}/{report.endings_total} "
              f"({report.coverage:.0%})")
        print("-" * 60)

        if report.unreachable_endings:
            print("[未达成结局] —— 这些结局玩家根本走不到:")
            for e in report.unreachable_endings:
                print(f"  ✗ {e}")
        else:
            print("[未达成结局] 无")

        print("-" * 60)
        if report.dead_ends:
            print("[死路] 走到这里没有结局也没有选项:")
            for d in sorted(set(report.dead_ends))[:20]:
                print(f"  ! {d}")
        else:
            print("[死路] 无")

        if report.errors:
            print("-" * 60)
            print(f"[剧本断裂] {len(report.errors)} 处:")
            for e in report.errors[:20]:
                print(f"  ✗ {e}")

        if report.max_steps_hit:
            print("-" * 60)
            print("[警告] 达到最大深度限制，穷举可能不完整")

        print("-" * 60)
        print("[选项热点] 被选择最多的目标节点（数值失衡信号）:")
        for target, count in sorted(
            report.route_choice_counts.items(), key=lambda kv: -kv[1]
        )[:10]:
            print(f"  {target}: {count}")
