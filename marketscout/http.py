"""Tiny JSON-over-HTTP helper (standard library only)."""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request

USER_AGENT = "marketscout/0.1 (+https://github.com/loginov1/marketscout)"


class HttpError(RuntimeError):
    def __init__(self, status: int, message: str):
        super().__init__(f"HTTP {status}: {message}")
        self.status = status


def get_json(url: str, params: dict | None = None, headers: dict | None = None, data: bytes | None = None,
             timeout: float = 30) -> dict:
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params, doseq=True)
    req = urllib.request.Request(url, data=data, headers={"User-Agent": USER_AGENT,
                                                          "Accept": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        try:
            d = json.loads(body)
            if isinstance(d.get("errors"), list):
                body = "; ".join(f"{x.get('errorId', '')}: {x.get('message', '')}" for x in d["errors"])
            elif d.get("error"):
                body = f"{d['error']}: {d.get('error_description', '')}".strip(": ")
        except ValueError:
            pass
        raise HttpError(e.code, body[:400]) from None
