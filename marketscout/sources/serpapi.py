"""Amazon and Google Shopping results through SerpApi (https://serpapi.com, free tier 250 searches/month).

SerpApi is a paid, legal intermediary for search-engine and marketplace result pages; one search per
market per query counts against your quota.
"""
from __future__ import annotations

import re

from .. import http, secrets
from ..models import Listing
from .base import Query, Source

API = "https://serpapi.com/search.json"
AMAZON = {  # country -> (amazon_domain, language, currency)
    "ES": ("amazon.es", "es_ES", "EUR"), "DE": ("amazon.de", "de_DE", "EUR"),
    "FR": ("amazon.fr", "fr_FR", "EUR"), "IT": ("amazon.it", "it_IT", "EUR"),
    "NL": ("amazon.nl", "nl_NL", "EUR"), "GB": ("amazon.co.uk", "en_GB", "GBP"),
    "US": ("amazon.com", "en_US", "USD"), "CA": ("amazon.ca", "en_CA", "CAD"),
}
GOOGLE = {  # country -> (gl, hl, currency)
    "ES": ("es", "es", "EUR"), "DE": ("de", "de", "EUR"), "FR": ("fr", "fr", "EUR"),
    "IT": ("it", "it", "EUR"), "NL": ("nl", "nl", "EUR"), "PT": ("pt", "pt", "EUR"),
    "GB": ("uk", "en", "GBP"), "US": ("us", "en", "USD"), "CA": ("ca", "en", "CAD"),
}
# Google Shopping also lists peer-to-peer marketplaces: those offers are private sellers, not shops.
C2C = re.compile(r"wallapop|vinted|milanuncios|todocoleccion|kleinanzeigen|leboncoin|subito|marktplaats|ebay", re.I)
NEW_WORDS = re.compile(r"\bnuev[oa]s?\b|precintad|sealed|brand new|\bneu\b|ovp|neuf|nuovo", re.I)
LIKE_NEW = re.compile(r"(casi|como|wie|comme|come|like|as)\s+(nuev|neu|neuf|nuov|new)", re.I)
FIRST_ORDER = re.compile(r"primer pedido|first order|erste bestellung|premier achat|primo ordine", re.I)
FREE = re.compile(r"\b(free|gratis|gratuit|kostenlos|gratuito|gratuita|envío gratis)\b", re.I)


def _price(it):
    p = it.get("extracted_price")
    if p is None:  # Amazon sometimes only lists purchase options
        opts = [o.get("extracted_primary_price") for o in it.get("purchase_options") or []]
        opts = [o for o in opts if isinstance(o, (int, float))]
        p = min(opts) if opts else None
    if p is None and isinstance(it.get("price"), str):
        m = re.search(r"\d[\d.,]*", it["price"])
        if m:
            s = m.group(0)
            s = s.replace(".", "").replace(",", ".") if re.search(r",\d{2}$", s) else s.replace(",", "")
            try:
                p = float(s)
            except ValueError:
                p = None
    return p


def _condition(text: str) -> str:
    t = (text or "").lower()
    if any(w in t for w in ("refurb", "reacondicionado", "renewed", "generalüberholt", "ricondizionato",
                            "reconditionné")):
        return "refurbished"
    if any(w in t for w in ("used", "usado", "gebraucht", "usato", "occasion", "segunda mano")):
        return "used"
    return "new"


class _SerpApi(Source):
    secrets = ("serpapi_key",)

    def _get(self, params: dict) -> dict:
        return http.get_json(API, {**params, "api_key": secrets.get("serpapi_key", self.cfg)}, timeout=60)


class AmazonSource(_SerpApi):
    name = "amazon"
    description = "Amazon search results (ES, DE, FR, IT, NL, UK, US, CA) via SerpApi"
    markets = tuple(AMAZON)

    def search(self, q: Query) -> list[Listing]:
        out = []
        for market in q.markets:
            if market.upper() not in AMAZON:
                continue
            domain, lang, cur = AMAZON[market.upper()]
            d = self._get({"engine": "amazon", "amazon_domain": domain, "language": lang, "k": q.text})
            for it in d.get("organic_results", []):
                title = it.get("title", "")
                asin = it.get("asin") or ""
                delivery = " ".join(it.get("delivery") or []) if isinstance(it.get("delivery"), list) \
                    else str(it.get("delivery") or "")
                out.append(Listing(
                    source=self.name, source_id=f"{domain}/{asin}", title=title,
                    url=f"https://www.{domain}/dp/{asin}" if asin else it.get("link", ""),
                    price=_price(it), currency=cur,
                    shipping=0.0 if (it.get("prime") or (FREE.search(delivery) and not FIRST_ORDER.search(delivery)))
                    else None,
                    marketplace=market.upper(), item_country="",
                    condition=_condition(title), seller="Amazon" if it.get("prime") else "",
                    seller_type="business", seller_rating=None, seller_reviews=None,
                    returns_days=30 if it.get("prime") else None,
                    extra={"rating": it.get("rating"), "reviews": it.get("reviews"),
                           "sponsored": bool(it.get("sponsored")), "delivery": delivery}))
        return out


class GoogleShoppingSource(_SerpApi):
    name = "google_shopping"
    description = "Google Shopping: new and refurbished offers from many shops via SerpApi"
    markets = tuple(GOOGLE)

    def search(self, q: Query) -> list[Listing]:
        out = []
        for market in q.markets:
            if market.upper() not in GOOGLE:
                continue
            gl, hl, cur = GOOGLE[market.upper()]
            d = self._get({"engine": "google_shopping", "q": q.text, "gl": gl, "hl": hl})
            for it in d.get("shopping_results", []):
                delivery = str(it.get("delivery") or "")
                cond = it.get("second_hand_condition") or ""
                pid = it.get("product_id") or it.get("position")
                store = it.get("source", "")
                c2c = bool(C2C.search(store))
                if cond:
                    condition = _condition(cond)
                elif c2c:  # marketplace listing: used unless the title says otherwise
                    t = it.get("title", "")
                    condition = "new" if NEW_WORDS.search(t) and not LIKE_NEW.search(t) else "used"
                else:
                    condition = "new"
                out.append(Listing(
                    source=self.name, source_id=f"{market.upper()}/{pid}", title=it.get("title", ""),
                    url=it.get("link") or it.get("product_link", ""), price=_price(it), currency=cur,
                    shipping=0.0 if FREE.search(delivery) else None, marketplace=market.upper(),
                    item_country=market.upper(), condition=condition, condition_raw=cond, store=store,
                    seller=store, seller_type="unknown" if c2c else "business",
                    extra={"rating": it.get("rating"), "reviews": it.get("reviews"), "delivery": delivery,
                           "via_marketplace": c2c}))
        return out
