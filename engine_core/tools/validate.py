"""剧本校验命令。CI 里必须跑这个 —— 有错误就阻止合并。"""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "engine_core"))

from dialect_vn.loader import Project, Validator  # noqa: E402


def main() -> int:
    project = Project.load(PROJECT_ROOT)
    validator = Validator(project)
    errors, warnings = validator.run()

    print(f"场景 {len(project.scenes)} · 节点 {len(project.node_index)} · "
          f"角色 {len(project.cast)} · 结局 {len(project.all_endings())}")
    print("-" * 60)

    if errors:
        print(f"[错误] {len(errors)} 条")
        for e in errors:
            print(f"  x {e}")
    else:
        print("[错误] 0 条")

    if warnings:
        print(f"[警告] {len(warnings)} 条")
        for w in warnings:
            print(f"  ! {w}")
    else:
        print("[警告] 0 条")

    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
