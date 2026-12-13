"""引擎单元测试。运行: python -m tools.test

这些测试锁住的是「团队协作时最容易被改坏」的行为。
"""

from __future__ import annotations

import sys
import unittest
from dataclasses import replace
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "engine_core"))

from dialect_vn.interpreter import Interpreter  # noqa: E402
from dialect_vn.loader import Project, Validator  # noqa: E402
from dialect_vn.playtest import Playtester  # noqa: E402
from dialect_vn.renpy_export import export_project  # noqa: E402
from dialect_vn.schema import GameState  # noqa: E402


class TestProjectLoad(unittest.TestCase):
    def setUp(self) -> None:
        self.p = Project.load(PROJECT_ROOT)

    def test_loads_expected_counts(self) -> None:
        self.assertGreater(len(self.p.scenes), 0)
        self.assertGreater(len(self.p.node_index), 0)
        self.assertEqual(len(self.p.cast), 5)

    def test_cast_has_one_protagonist_and_three_routes(self) -> None:
        protags = [c for c in self.p.cast.values() if c.is_protagonist]
        routes = [c for c in self.p.cast.values() if c.is_route]
        self.assertEqual(len(protags), 1, "必须且只能有一个主控")
        self.assertEqual(len(routes), 3, "本项目设计为 3 条路线")

    def test_successor_index_is_consistent(self) -> None:
        for node_id, nxt in self.p.successor.items():
            self.assertIn(node_id, self.p.node_index)
            self.assertIn(nxt, self.p.node_index)

    def test_split_script_directory_is_supported(self) -> None:
        """按章节拆分文件后仍应正常加载（团队并行改剧本的前提）。"""
        script_dir = PROJECT_ROOT / "game_data" / "script"
        self.assertTrue(script_dir.is_dir(), "剧本应按章节拆分到 game_data/script/")
        p = Project.load(PROJECT_ROOT)
        self.assertGreater(len(p.scenes), 0)


class TestValidator(unittest.TestCase):
    def setUp(self) -> None:
        self.p = Project.load(PROJECT_ROOT)
        self.v = Validator(self.p)

    def _patch(self, node_id: str, **changes) -> None:
        """替换一个节点（Node 是 frozen dataclass，需用 replace 构造新实例）。"""
        old = self.p.node_index[node_id]
        self.p.node_index[node_id] = replace(old, **changes)

    def test_sample_project_has_no_errors(self) -> None:
        errors, _ = self.v.run()
        self.assertEqual(errors, [], f"示例项目不应有错误: {errors}")

    def test_detects_dangling_jump(self) -> None:
        self._patch("ch01_n002", target="nonexistent_node")
        errors, _ = self.v.run()
        self.assertTrue(any("nonexistent_node" in e for e in errors))

    def test_detects_unknown_speaker(self) -> None:
        self._patch("ch01_n004", speaker="ghost")
        errors, _ = self.v.run()
        self.assertTrue(any("ghost" in e for e in errors))

    def test_detects_var_prefix(self) -> None:
        self._patch("ch01_n005", var="var.day")
        errors, _ = self.v.run()
        self.assertTrue(any("var." in e for e in errors))

    def test_detects_bad_affection_target(self) -> None:
        self._patch("ch01_n005", var="affection.nobody")
        errors, _ = self.v.run()
        self.assertTrue(any("nobody" in e for e in errors))

    def test_detects_duplicate_node_id(self) -> None:
        scene = self.p.scenes["ch01_train"]
        dup = replace(scene.nodes[1], id=scene.nodes[0].id)
        self.p.scenes["ch01_train"] = replace(scene, nodes=(scene.nodes[0], dup) + scene.nodes[2:])
        errors, _ = self.v.run()
        self.assertTrue(any("重复" in e for e in errors))


class TestInterpreter(unittest.TestCase):
    def setUp(self) -> None:
        self.p = Project.load(PROJECT_ROOT)
        self.i = Interpreter(self.p)

    def test_condition_evaluation(self) -> None:
        s = GameState()
        s.add_affection("zhang_wei", 3)
        self.assertTrue(self.i.eval_condition('affection("zhang_wei") >= 3', s))
        self.assertFalse(self.i.eval_condition('affection("zhang_wei") >= 4', s))
        self.assertTrue(self.i.eval_condition('flag("x")', s) is False)
        s.flags.add("x")
        self.assertTrue(self.i.eval_condition('flag("x")', s))
        self.assertTrue(self.i.eval_condition('not flag("y")', s))

    def test_sequential_advance_reaches_ending(self) -> None:
        s = GameState(current_node="ch01_n002")
        events = self.i.run_from(s)
        kinds = [e.kind for e in events]
        self.assertIn("choice", kinds, "应推进到第一个选项点")
        self.assertEqual(s.current_node, "ch01_n007")

    def test_choice_event_lists_available_options(self) -> None:
        s = GameState(current_node="ch01_n007")
        events = self.i.run_from(s)
        choice = [e for e in events if e.kind == "choice"][0]
        self.assertEqual(len(choice.payload["options"]), 3)

    def test_affection_set_applies(self) -> None:
        s = GameState(current_node="ch01_n005")
        self.i.run_from(s)
        self.assertEqual(s.vars.get("day"), 1)

    def test_no_infinite_loop_on_sequential_nodes(self) -> None:
        """回归测试：早期版本 current_node 停在原地导致死循环。"""
        s = GameState(current_node="ch01_n002")
        events = self.i.run_from(s)  # 若有死循环会抛 max_steps 异常
        self.assertLess(len(events), 1000)


class TestPlaytest(unittest.TestCase):
    def test_all_endings_reachable(self) -> None:
        p = Project.load(PROJECT_ROOT)
        report = Playtester(p).run()
        self.assertEqual(report.unreachable_endings, [], "存在玩家走不到的结局")
        self.assertEqual(report.dead_ends, [], "存在死路")
        self.assertGreater(report.total_paths, 0)


class TestExport(unittest.TestCase):
    def test_export_produces_rpy(self) -> None:
        import tempfile

        p = Project.load(PROJECT_ROOT)
        with tempfile.TemporaryDirectory() as td:
            counts = export_project(p, td)
            self.assertGreater(counts["scenes"], 0)
            rpy_files = list(Path(td).glob("*.rpy"))
            self.assertTrue(rpy_files)
            content = rpy_files[0].read_text(encoding="utf-8")
            self.assertIn("label ", content)
            # 不应出现关键字粘连
            self.assertNotIn("with fade", content.replace(" with fade", ""))


if __name__ == "__main__":
    unittest.main(verbosity=2)
