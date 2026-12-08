"""Source registry: built-in official sources plus plugins (entry points and local plugin folders)."""
from __future__ import annotations

import importlib.metadata
import importlib.util
from pathlib import Path

from .base import Query, Source
from .ebay import EbaySource
from .serpapi import AmazonSource, GoogleShoppingSource

BUILTIN = [EbaySource, AmazonSource, GoogleShoppingSource]

__all__ = ["Query", "Source", "available"]


def _from_folder(folder: Path) -> list[type[Source]]:
    found = []
    for f in sorted(folder.expanduser().glob("*.py")):
        if f.name.startswith("_"):
            continue
        spec = importlib.util.spec_from_file_location(f"marketscout_plugin_{f.stem}", f)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        found += list(getattr(mod, "SOURCES", []))
    return found


def available(cfg: dict) -> dict[str, type[Source]]:
    classes = list(BUILTIN)
    for ep in importlib.metadata.entry_points(group="marketscout.sources"):
        obj = ep.load()
        classes += obj if isinstance(obj, (list, tuple)) else [obj]
    for folder in (cfg.get("plugins") or {}).get("paths", []):
        classes += _from_folder(Path(folder))
    return {c.name: c for c in classes}
