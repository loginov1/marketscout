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

    def summary(self, description_chars: int = 200, offers: int = 3) -> dict:
        """Compact form for agents: every token here lands in the model's context.

        An absent field is unknown or empty (the landed notes say "shipping unknown" when it
        matters). `source`/`source_id` live in `ref`, images are dropped, aggregator offers are
        cut to the cheapest few. `listing_details(ref)` returns everything.
        """
        d = {"ref": self.ref, "title": self.title, "url": self.url}
        keep = ("price", "currency", "shipping", "marketplace", "item_country", "condition", "seller",
                "seller_type", "seller_rating", "seller_reviews", "returns_days", "warranty",
                "distance_km", "location", "listed_at")
        for k in keep:
            v = getattr(self, k)
            if v not in (None, "", "unknown"):
                d[k] = round(v, 2) if isinstance(v, float) else v
        if self.condition_raw and self.condition_raw.lower() != self.condition:
            d["condition_raw"] = self.condition_raw[:60]
        if self.store and self.store != self.seller:
            d["store"] = self.store
        if self.auction:
            d["auction"] = True
            if self.auction_end:
                d["auction_end"] = self.auction_end
        if self.description and description_chars:
            d["description"] = self.description[:description_chars]
        extra = {k: v for k, v in self.extra.items() if v not in (None, "", False, [], {})}
        if extra.get("shipping_currency") == self.currency:
            extra.pop("shipping_currency")
        if "offers" in extra:
            priced = [o for o in extra["offers"] if o.get("total") is not None or o.get("price") is not None]
            priced.sort(key=lambda o: o["total"] if o.get("total") is not None else o["price"])
            extra["offers"] = [{k: o[k] for k in ("store", "price", "shipping", "total", "link")
                                if o.get(k) not in (None, "")} for o in priced[:offers]]
        extra.pop("aspects", None)  # item specifics: details only
        if extra:
            d["extra"] = extra
        if self.landed:
            L = self.landed
            ld = {"total": L.total, "currency": L.currency}
            if self.currency and self.currency != L.currency:  # converted figures add information
                ld["price"] = L.price
                if L.shipping is not None:
                    ld["shipping"] = L.shipping
            for k in ("vat", "duty", "fees"):
                if getattr(L, k):
                    ld[k] = getattr(L, k)
            if L.is_import:
                ld["is_import"] = True
            if L.estimated:
                ld["estimated"] = True
            if L.notes:
                ld["notes"] = L.notes
            d["landed"] = ld
        return d
