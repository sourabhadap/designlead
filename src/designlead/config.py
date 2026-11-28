"""Config loading: packaged defaults, overridden by the user's designlead.toml."""

from __future__ import annotations

import os
import tomllib
from importlib import resources
from pathlib import Path


def default_text() -> str:
    return resources.files("designlead").joinpath("defaults/profile.toml").read_text(encoding="utf-8")


def _merge(base: dict, override: dict) -> dict:
    out = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value  # lists and scalars replace
    return out


def config_path(path: str | os.PathLike | None = None) -> Path:
    return Path(path or os.environ.get("DESIGNLEAD_CONFIG") or "designlead.toml")


def load_config(path: str | os.PathLike | None = None) -> dict:
    cfg = tomllib.loads(default_text())
    p = config_path(path)
    if p.exists():
        cfg = _merge(cfg, tomllib.loads(p.read_text(encoding="utf-8")))
    return cfg
