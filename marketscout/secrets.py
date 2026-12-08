"""API keys. Never stored in the repository or in the config file itself.

Lookup order for a secret named e.g. "ebay_client_id":
  1. environment variable MARKETSCOUT_EBAY_CLIENT_ID
  2. explicit mapping in config [secrets]: "env:VAR", "keychain:service" (macOS) or "keyring:service/user"
  3. the `keyring` package (service "marketscout", user = name), if installed
  4. macOS Keychain service "marketscout-<name>"
"""
from __future__ import annotations

import getpass
import os
import subprocess
import sys

KNOWN = {
    "ebay_client_id": "eBay production App ID (Client ID)",
    "ebay_client_secret": "eBay production Cert ID (Client Secret)",
    "serpapi_key": "SerpApi API key (Amazon and Google Shopping)",
}


class MissingSecret(RuntimeError):
    pass


def _keychain(service: str) -> str | None:
    if sys.platform != "darwin":
        return None
    r = subprocess.run(["/usr/bin/security", "find-generic-password", "-s", service, "-w"],
                       capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else None


def _keyring(service: str, user: str) -> str | None:
    try:
        import keyring  # optional dependency
    except ImportError:
        return None
    try:
        return keyring.get_password(service, user)
    except Exception:
        return None


def get(name: str, cfg: dict | None = None, required: bool = True) -> str | None:
    value = os.environ.get("MARKETSCOUT_" + name.upper())
    spec = ((cfg or {}).get("secrets") or {}).get(name)
    if not value and spec:
        kind, _, where = spec.partition(":")
        if kind == "env":
            value = os.environ.get(where)
        elif kind == "keychain":
            value = _keychain(where)
        elif kind == "keyring":
            service, _, user = where.partition("/")
            value = _keyring(service, user or name)
    if not value:
        value = _keyring("marketscout", name) or _keychain(f"marketscout-{name}")
    if not value and required:
        raise MissingSecret(f"missing secret {name!r} ({KNOWN.get(name, '')}). "
                            f"Set it with: marketscout secrets set {name}")
    return value


def set_interactive(name: str) -> str:
    """Prompt without echo and store in keyring, or in the macOS Keychain when keyring is absent."""
    if not sys.stdin.isatty():
        raise SystemExit("Run this in an interactive terminal.")
    value = "".join(getpass.getpass(f"{KNOWN.get(name, name)} (hidden): ").split())
    if not value:
        raise SystemExit("Nothing entered; nothing stored.")
    try:
        import keyring
        keyring.set_password("marketscout", name, value)
        return "keyring (service 'marketscout')"
    except ImportError:
        pass
    if sys.platform == "darwin":
        subprocess.run(["/usr/bin/security", "add-generic-password", "-U", "-s", f"marketscout-{name}",
                        "-a", getpass.getuser(), "-w", value], check=True)
        return f"macOS Keychain (service 'marketscout-{name}')"
    raise SystemExit("No secret store available: pip install 'marketscout[keyring]' "
                     f"or export MARKETSCOUT_{name.upper()}.")
