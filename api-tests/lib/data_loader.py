"""YAML / JSON 测试数据加载。"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_DATA_DIR = _PROJECT_ROOT / "data"


def data_path(*parts: str) -> Path:
    return _DATA_DIR.joinpath(*parts)


def load_yaml(*parts: str) -> Any:
    path = data_path(*parts)
    if not path.is_file():
        raise FileNotFoundError(f"测试数据文件不存在: {path}")
    with path.open(encoding="utf-8") as fp:
        return yaml.safe_load(fp)


def load_case_data(name: str) -> dict[str, Any]:
    """加载 data/<name>.yaml，返回 dict。"""
    raw = load_yaml(f"{name}.yaml")
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise TypeError(f"测试数据根节点必须是 mapping: data/{name}.yaml")
    return raw
