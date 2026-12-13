"""导出 Ren'Py 脚本命令。改完剧本跑一次，生成 .rpy。"""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "engine_core"))

from dialect_vn.loader import Project  # noqa: E402
from dialect_vn.renpy_export import export_project  # noqa: E402


def main() -> int:
    project = Project.load(PROJECT_ROOT)
    out = PROJECT_ROOT / "renpy" / "game"
    counts = export_project(project, out)
    print(f"导出完成 -> {out}")
    print(f"  场景 {counts['scenes']} · 台词 {counts['lines']} · "
          f"选项组 {counts['choices']} · 结局 {counts['endings']}")
    print("  提示：renpy/game/options.rpy 里有字体与 Steam 接入的待办清单")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
