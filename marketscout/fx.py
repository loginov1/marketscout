"""Exchange rates: European Central Bank reference rates via frankfurter.app, cached for a day."""
from __future__ import annotations

import datetime as dt
import json

from . import config, http

API = "https://api.frankfurter.app/latest"


class Rates:
    def __init__(self, base: str = "EUR", rates: dict | None = None):
        self.base = base
        self._rates = rates  # units of currency per 1 base; None = load lazily

    def _load(self) -> dict:
        if self._rates is None:
            f = config.cache_dir() / f"fx-{self.base}.json"
            today = dt.date.today().isoformat()
            if f.exists():
                cached = json.loads(f.read_text())
                if cached.get("fetched") == today:
                    self._rates = cached["rates"]
            if self._rates is None:
                d = http.get_json(API, {"from": self.base})
                self._rates = {**d["rates"], self.base: 1.0}
                f.write_text(json.dumps({"fetched": today, "rates": self._rates}))
        return self._rates

    def convert(self, amount: float | None, currency: str | None, to: str | None = None) -> float | None:
        """Convert amount from currency into `to` (default: base)."""
        if amount is None:
            return None
        to = to or self.base
        currency = (currency or self.base).upper()
        if currency == to:
            return amount
        r = self._load()
        if currency not in r or to not in r:
            raise KeyError(f"no exchange rate for {currency}->{to}")
        return amount / r[currency] * r[to]
