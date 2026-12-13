"""自动试玩命令：穷举所有路径，报告结局覆盖率与死路。"""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "engine_core"))

from dialect_vn.loader import Project  # noqa: E402
from dialect_vn.playtest import Playtester  # noqa: E402


def main() -> int:
    project = Project.load(PROJECT_ROOT)
    tester = Playtester(project)
    report = tester.run()
    tester.print_report(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
