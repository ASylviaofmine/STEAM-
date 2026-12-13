"""命令行工具入口。

用法（在项目根目录执行）:
    python -m tools.validate          # 校验剧本，报错退出码 1
    python -m tools.export            # 导出 Ren'Py 脚本
    python -m tools.playtest          # 自动跑一遍所有路径，产出结局覆盖率报告
"""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "engine_core"))

from dialect_vn.loader import Project, Validator  # noqa: E402
from dialect_vn.playtest import Playtester  # noqa: E402
from dialect_vn.renpy_export import export_project  # noqa: E402


def main() -> int:
    print(__doc__)
    print("可用命令: validate, export, playtest")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
