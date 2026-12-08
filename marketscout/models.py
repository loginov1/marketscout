"""The common listing format every source returns."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

CONDITIONS = ("new", "refurbished", "used", "parts", "unknown")


@dataclass
class Landed:
    """Price delivered to your door, in your currency. `estimated` is True when a figure is a guess."""
    total: float
    currency: str
    price: float
    shipping: float | None
    vat: float = 0.0
    duty: float = 0.0
    fees: float = 0.0
    is_import: bool = False
    estimated: bool = False
    notes: list[str] = field(default_factory=list)


@dataclass
class Listing:
    source: str                      # e.g. "ebay", "amazon", "google_shopping"
    source_id: str                   # id within the source; "source:source_id" identifies a listing
    title: str
    url: str
    price: float | None
    currency: str | None
    shipping: float | None = None    # None = unknown; 0 = free
    marketplace: str = ""            # e.g. "ES", "DE", "US" (the site searched)
    item_country: str = ""           # where the item ships from, ISO 3166-1 alpha-2
    condition: str = "unknown"       # one of CONDITIONS
    condition_raw: str = ""
    seller: str = ""
    seller_type: str = "unknown"     # business / individual / unknown
    seller_rating: float | None = None   # percent positive
    seller_reviews: int | None = None
    returns_days: int | None = None  # None = unknown; 0 = no returns
    warranty: str = ""               # as stated by the seller, free text
    auction: bool = False
    auction_end: str = ""
    distance_km: float | None = None
    location: str = ""
    listed_at: str = ""
    store: str = ""                  # shop name for aggregators (Google Shopping)
    description: str = ""            # filled by details()
    image: str = ""
    extra: dict = field(default_factory=dict)
    landed: Landed | None = None

    @property
    def ref(self) -> str:
        return f"{self.source}:{self.source_id}"

    def to_dict(self, description_chars: int | None = None) -> dict:
        d = asdict(self)
        d["ref"] = self.ref
        if description_chars is not None and d["description"]:
            d["description"] = d["description"][:description_chars]
        return d
