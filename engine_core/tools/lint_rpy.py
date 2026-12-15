"""Ren'Py 脚本引用检查命令。

在 CI 里必须跑 —— 导出后的 .rpy 才是真正会被 Ren'Py 加载的东西，
JSON 校验通过不代表游戏能跑。

用法: python -m tools.lint_rpy
"""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "engine_core"))

from dialect_vn.rpy_lint import RpyLinter  # noqa: E402


def main() -> int:
    rpy_dir = PROJECT_ROOT / "renpy" / "game"
    if not rpy_dir.is_dir():
        print(f"找不到 {rpy_dir}，请先运行 python -m tools.export")
        return 1

    linter = RpyLinter(rpy_dir)
    issues = linter.run()
    linter.print_report()

    errors = [i for i in issues if i.severity == "error"]
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
