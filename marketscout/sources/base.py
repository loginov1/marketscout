"""Source interface. A source wraps one marketplace or price API.

To add a source, subclass Source and either ship it in a package that declares an entry point in
group "marketscout.sources", or drop a .py file defining `SOURCES = [YourSource]` in a folder listed in
your config under [plugins] paths. Repository sources use official APIs only.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..models import Listing


@dataclass
class Query:
    text: str
    markets: list[str]                 # ISO country codes of sites to search, e.g. ["ES", "DE", "US"]
    min_price: float | None = None     # in home currency
    max_price: float | None = None
    condition: str = "any"             # any / new / used / refurbished
    limit: int = 50                    # per market
    ship_to: str = "ES"
    postal_code: str = ""
    extra: dict = field(default_factory=dict)


class Source:
    name = "base"
    description = ""
    official = True                    # uses a documented, permitted API
    secrets: tuple[str, ...] = ()      # names needed from marketscout.secrets
    markets: tuple[str, ...] = ()      # markets supported; empty = market-agnostic

    def __init__(self, cfg: dict, rates):
        self.cfg = cfg
        self.rates = rates

    def search(self, q: Query) -> list[Listing]:
        raise NotImplementedError

    def details(self, source_id: str) -> Listing:
        """Full listing (description, returns, seller…). Optional."""
        raise NotImplementedError(f"{self.name} has no details()")

    def supports(self, market: str) -> bool:
        return not self.markets or market.upper() in self.markets
