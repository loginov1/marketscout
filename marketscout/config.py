"""User configuration: ~/.config/marketscout/config.toml (or $MARKETSCOUT_CONFIG).

Everything personal (where you live, which sources you use, where your secrets are) lives in this
file, outside the repository. See examples/config.example.toml.
"""
from __future__ import annotations

import copy
import os
from pathlib import Path
import tomllib

DEFAULTS = {
    "home": {
        "country": "ES",        # delivery country: drives VAT and customs
        "currency": "EUR",      # currency for landed totals
        "postal_code": "",      # optional: sharper shipping quotes on eBay
        "latitude": None,       # optional: distance for sources with pickup (plugins)
        "longitude": None,
        "radius_km": 30,
    },
    "search": {
        "sources": ["ebay"],                    # enabled by default
        "markets": ["ES", "DE", "FR", "IT", "NL"],  # marketplaces searched by default
        "far_markets": ["GB", "US", "CA"],      # searched with --far (shipping + customs)
        "limit": 50,
    },
    "import": {
        # Courier/postal clearance fee charged to you on imports. Postal operators usually charge
        # less than express couriers; eBay's own import charges override this when available.
        "handling_fee": 15.0,
        # Customs duty rate by category (fraction). Unknown categories use "default" and are
        # flagged as estimates. Most phones, laptops, tablets and smartwatches are 0 % in the EU
        # (WTO Information Technology Agreement); check TARIC for anything else.
        "duty": {"default": 0.0, "phone": 0.0, "laptop": 0.0, "tablet": 0.0, "smartwatch": 0.0,
                 "camera": 0.0, "headphones": 0.0, "clothing": 0.12, "shoes": 0.08, "bicycle": 0.14},
    },
    "basket": {
        # A plan with one more shop must save at least this much (home currency) to win:
        # every extra shop means another parcel, another delivery to wait for, another return.
        "extra_store_penalty": 5.0,
        "default_shipping": 4.95,   # assumed per shop when the shipping cost is unknown
        "markets": [],              # default: your home country only
        "sources": ["google_shopping", "amazon"],  # shops, not single sellers: best for baskets
        "max_stores": 3,
    },
    # Free-text priorities the Claude skill reads and applies when ranking (e.g. "health first:
    # no plastic in contact with food", "flicker-free lighting"). Not used by the CLI itself.
    "preferences": {"notes": []},
    "secrets": {},   # name -> "env:VAR" | "keychain:service" | "keyring:service/user"
    "plugins": {"paths": []},
}


def path() -> Path:
    env = os.environ.get("MARKETSCOUT_CONFIG")
    if env:
        return Path(env).expanduser()
    base = os.environ.get("XDG_CONFIG_HOME") or "~/.config"
    return Path(base).expanduser() / "marketscout" / "config.toml"


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def load(p: Path | None = None) -> dict:
    p = p or path()
    if not p.exists():
        return copy.deepcopy(DEFAULTS)
    with p.open("rb") as f:
        return _merge(DEFAULTS, tomllib.load(f))


def cache_dir() -> Path:
    base = os.environ.get("XDG_CACHE_HOME") or "~/.cache"
    d = Path(base).expanduser() / "marketscout"
    d.mkdir(parents=True, exist_ok=True)
    return d
