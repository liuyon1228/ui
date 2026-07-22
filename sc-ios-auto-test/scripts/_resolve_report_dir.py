#!/usr/bin/env python3
"""根据 pytest 参数解析本次运行的报告目录（供 shell 脚本调用）。"""
from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "pye2e"))

from lib.report_utils import (  # noqa: E402
    batch_report_dir,
    case_report_dir,
    slug_from_pytest_argv,
)


def _test_paths(argv: list[str]) -> list[str]:
    args = [a for a in argv if not a.startswith("-")]
    return [a for a in args if ".py" in a or ".yaml" in a or a.startswith(("pye2e/", "flows/"))]


def _path_is_directory(raw: str) -> bool:
    """判断 pytest 参数是否指向目录（批量收集用例）。"""
    file_part = raw.split("::", 1)[0]
    path = Path(file_part)
    if not path.is_absolute():
        path = _ROOT / path
    try:
        return path.is_dir()
    except OSError:
        return file_part.endswith("/") or file_part.endswith(("/tests", "/recorded", "/flows"))


def is_batch_run(argv: list[str]) -> bool:
    """多文件、目录、或带 -k 过滤的收集视为批量。"""
    paths = _test_paths(argv)
    if len(paths) != 1:
        return True
    if _path_is_directory(paths[0]):
        return True
    # 单文件但用 -k 过滤也可能变成 0/多个用例；稳妥起见仍按单用例目录归档，
    # 仅当明确传多个路径或目录时走 batches/
    return False


def main(argv: list[str]) -> None:
    if argv and argv[0] == "--batch":
        print(1 if is_batch_run(argv[1:]) else 0)
        return

    slug = slug_from_pytest_argv(argv)
    if is_batch_run(argv):
        print(batch_report_dir(_ROOT, slug))
    else:
        print(case_report_dir(_ROOT, slug))


if __name__ == "__main__":
    main(sys.argv[1:])
