"""引擎单元测试。运行: python -m tools.test

这些测试锁住的是「团队协作时最容易被改坏」的行为。
"""

from __future__ import annotations

import re
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "engine_core"))

from dialect_vn.interpreter import Interpreter  # noqa: E402
from dialect_vn.loader import Project, Validator  # noqa: E402
from dialect_vn.playtest import Playtester  # noqa: E402
from dialect_vn.renpy_export import export_project  # noqa: E402
from dialect_vn.rpy_lint import RpyLinter  # noqa: E402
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

    def test_detects_entry_skipping_nodes(self) -> None:
        """回归测试：入口指向第二个节点时，第一个节点被静默跳过。"""
        scene = self.p.scenes["ch01_train"]
        self.p.scenes["ch01_train"] = replace(scene, entry=scene.nodes[1].id)
        _, warnings = self.v.run()
        self.assertTrue(any("跳过" in w for w in warnings))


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

    def test_every_node_becomes_a_label(self) -> None:
        """回归测试：早期版本只在场景级生成 label，
        导致导出的 jump 全部指向不存在的 label，Ren'Py 启动即崩。"""
        p = Project.load(PROJECT_ROOT)
        with tempfile.TemporaryDirectory() as td:
            export_project(p, td)
            labels: set[str] = set()
            for f in Path(td).glob("*.rpy"):
                text = f.read_text(encoding="utf-8")
                labels |= set(re.findall(r"^\s*label\s+(\w+)", text, re.M))
            # 每个节点都应有对应 label
            for node_id in p.node_index:
                self.assertIn(node_id, labels, f"节点 {node_id} 没有对应的 label")

    def test_scene_entry_label_exists(self) -> None:
        """场景入口 label 必须存在，且指向第一个节点（否则前面的节点被跳过）。"""
        p = Project.load(PROJECT_ROOT)
        with tempfile.TemporaryDirectory() as td:
            export_project(p, td)
            for scene in p.scenes.values():
                self.assertTrue(scene.entry)
                self.assertEqual(scene.entry, scene.nodes[0].id,
                                 f"场景 {scene.id} 的入口应是第一个节点")


class TestPlaceholder(unittest.TestCase):
    """占位图工具：保证任何机器上都能零依赖跑通。"""

    def test_png_is_valid(self) -> None:
        """生成的 PNG 必须有正确的签名与 CRC，否则 Ren'Py 加载会失败。"""
        import tempfile

        from tools.placeholder import write_png

        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "t.png"
            write_png(p, 8, 8, lambda y: b"\xff\x00\x00\xff" * 8)
            data = p.read_bytes()
            self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n", "PNG 签名错误")
            # 校验 IHDR 的尺寸
            import struct

            w, h = struct.unpack(">II", data[16:24])
            self.assertEqual((w, h), (8, 8))

    def test_row_factory_alignment(self) -> None:
        """回归测试：早期版本人形偏移到左侧，段拼接起点算错。"""
        from tools.placeholder import _sprite_row_factory

        row_factory = _sprite_row_factory("zhang_wei", "smile")
        w = 1200
        row = row_factory(300)  # 头部行
        self.assertEqual(len(row), w * 4, "行长度必须等于宽度 x 4")
        # 中间（600 附近）应该是不透明的（人形主体）
        alpha_center = row[600 * 4 + 3]
        self.assertEqual(alpha_center, 255, "人形中心应为不透明")
        # 最左侧应该透明
        alpha_left = row[3]
        self.assertEqual(alpha_left, 0, "左侧应为透明")


class TestRpyLint(unittest.TestCase):
    """引用检查器自身的回归测试。"""

    def setUp(self) -> None:
        self.rpy_dir = PROJECT_ROOT / "renpy" / "game"

    def test_project_has_no_reference_errors(self) -> None:
        linter = RpyLinter(self.rpy_dir)
        issues = linter.run()
        errors = [i for i in issues if i.severity == "error"]
        self.assertEqual(errors, [], f"存在引用错误: {errors}")

    def test_detects_missing_label(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / "a.rpy").write_text("label start:\n    jump nowhere\n", encoding="utf-8")
            issues = RpyLinter(d).run()
            self.assertTrue(any("nowhere" in i.message for i in issues))

    def test_detects_missing_screen(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / "a.rpy").write_text("label start:\n    call screen nope\n", encoding="utf-8")
            issues = RpyLinter(d).run()
            self.assertTrue(any("nope" in i.message for i in issues))

    def test_detects_missing_character(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / "a.rpy").write_text('label start:\n    ghost "hi"\n', encoding="utf-8")
            issues = RpyLinter(d).run()
            self.assertTrue(any("ghost" in i.message for i in issues))

    def test_style_attributes_are_not_mistaken_for_characters(self) -> None:
        """回归测试：color "#fff" 曾被误报成"未定义的 Character"。"""
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / "a.rpy").write_text(
                'screen s():\n    text "hi"\n        color "#FFFFFF"\n', encoding="utf-8"
            )
            issues = RpyLinter(d).run()
            errors = [i for i in issues if i.severity == "error"]
            self.assertEqual(errors, [], f"误报: {errors}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
