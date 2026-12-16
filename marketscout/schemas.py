"""Shapes of the MCP tool results. The MCP server publishes them as output schemas, so a client
knows what it gets before calling. Imported only by the MCP server (needs the mcp extra, which
brings pydantic and typing_extensions; pydantic needs typing_extensions.TypedDict on Python 3.11).

Optional keys (NotRequired) follow the compact rule: a key that is absent is unknown or empty.
"""
from __future__ import annotations

from typing import Any

from typing_extensions import NotRequired, TypedDict


class LandedSummary(TypedDict):
    """Delivered price in the user's currency. Only figures that add information are present."""
    total: float
    currency: str
    price: NotRequired[float]        # converted item price, when the listing is in another currency
    shipping: NotRequired[float]     # converted shipping, idem
    vat: NotRequired[float]
    duty: NotRequired[float]
    fees: NotRequired[float]         # clearance / handling fee on imports
    is_import: NotRequired[bool]
    estimated: NotRequired[bool]     # true: part of the total is a guess, see notes
    notes: NotRequired[list[str]]


class ListingSummary(TypedDict):
    """One search result. An absent key is unknown or empty: shipping absent = unknown,
    shipping 0 = free; returns_days 0 = no returns."""
    ref: str                         # "source:id", pass it to listing_details
    title: str
    url: str
    price: NotRequired[float]
    currency: NotRequired[str]
    shipping: NotRequired[float]
    marketplace: NotRequired[str]    # site searched, ISO country code
    item_country: NotRequired[str]   # ships from, ISO country code
    condition: NotRequired[str]      # new / refurbished / used / parts
    condition_raw: NotRequired[str]
    seller: NotRequired[str]
    seller_type: NotRequired[str]    # business / individual
    seller_rating: NotRequired[float]
    seller_reviews: NotRequired[int]
    returns_days: NotRequired[int]
    warranty: NotRequired[str]
    distance_km: NotRequired[float]
    location: NotRequired[str]
    listed_at: NotRequired[str]
    store: NotRequired[str]
    auction: NotRequired[bool]
    auction_end: NotRequired[str]
    description: NotRequired[str]
    extra: NotRequired[dict[str, Any]]  # source-specific facts (rating, delivery, offers...)
    landed: NotRequired[LandedSummary]


class SearchResult(TypedDict):
    markets: list[str]
    count: int
    errors: list[str]                # one failing source or market never stops the others
    results: list[ListingSummary]    # sorted by landed total, cheapest first


class Landed(TypedDict):
    """Full landed-cost breakdown (landed_cost tool, listing_details)."""
    total: float
    currency: str
    price: float
    shipping: float | None
    vat: float
    duty: float
    fees: float
    is_import: bool
    estimated: bool
    notes: list[str]


class ListingFull(TypedDict):
    """Everything known about one listing (listing_details)."""
    ref: str
    source: str
    source_id: str
    title: str
    url: str
    price: float | None
    currency: str | None
    shipping: float | None
    marketplace: str
    item_country: str
    condition: str
    condition_raw: str
    seller: str
    seller_type: str
    seller_rating: float | None
    seller_reviews: int | None
    returns_days: int | None
    warranty: str
    auction: bool
    auction_end: str
    distance_km: float | None
    location: str
    listed_at: str
    store: str
    description: str
    image: str
    extra: dict[str, Any]
    landed: Landed | None


class BasketLine(TypedDict):
    item: str
    title: str
    store: str
    url: str
    ref: str
    pack_size: int
    packs: int
    units: int
    price_each: float
    cost: float
    url_is_google: bool


class BasketPlan(TypedDict):
    stores: list[str]
    store_count: int
    items_cost: float
    shipping: dict[str, float]       # per shop, paid once
    shipping_estimated_for: list[str]
    total: float
    score: float                     # total + penalty per extra shop: lower is better
    missing: list[str]               # items no shop in this plan sells
    lines: list[BasketLine]


class BasketResult(TypedDict):
    plans: list[BasketPlan]          # best first, plus the lowest-total plan
    errors: list[str]


class Preferences(TypedDict):
    notes: list[str]                 # the user's standing priorities, free text


class SourceInfo(TypedDict):
    name: str
    description: str
    markets: list[str]
    official: bool                   # documented, permitted API
    default: bool                    # searched when no sources are given
