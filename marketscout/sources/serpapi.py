"""Amazon and Google Shopping results through SerpApi (https://serpapi.com, free tier 250 searches/month).

SerpApi is a paid, legal intermediary for search-engine and marketplace result pages; one search per
market per query counts against your quota.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time

from .. import config, http, secrets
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


def _money(text) -> float | None:
    """'+ 5,30 €' -> 5.3; 'Gratis' / 'Envío gratis' -> 0.0; anything else -> None."""
    if text is None:
        return None
    if isinstance(text, (int, float)):
        return float(text)
    t = str(text)
    if FREE.search(t) and not FIRST_ORDER.search(t):
        return 0.0
    if not re.search(r"[€$£]|\b(EUR|USD|GBP|CAD)\b", t):
        return None  # e.g. "Llega el 13 dic": a date, not a price
    m = re.search(r"\d[\d.,]*", t)
    if not m:
        return None
    n = m.group(0)
    n = n.replace(".", "").replace(",", ".") if re.search(r",\d{1,2}$", n) else n.replace(",", "")
    try:
        return float(n)
    except ValueError:
        return None


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-")[:24] or "shop"


# Google Shopping result links open only inside a Google search session. Each result carries a
# page token for SerpApi's immersive product API, which lists the shops with direct links; tokens
# are kept in a small cache so `details` can resolve a ref printed by an earlier search.
TOKENS_FILE = "google_tokens.json"
TOKENS_KEEP = 3000
_TOKENS_LOCK = threading.Lock()  # searches run in parallel threads


def _tokens_path():
    return config.cache_dir() / TOKENS_FILE


def remember_tokens(pairs: dict[str, str]) -> None:
    if not pairs:
        return
    with _TOKENS_LOCK:
        p = _tokens_path()
        try:
            data = json.loads(p.read_text()) if p.exists() else {}
        except ValueError:
            data = {}
        data.update({k: [v, time.time()] for k, v in pairs.items()})
        if len(data) > TOKENS_KEEP:
            data = dict(sorted(data.items(), key=lambda kv: kv[1][1])[-TOKENS_KEEP:])
        tmp = p.with_name(f".{p.name}.{os.getpid()}.{threading.get_ident()}.tmp")
        tmp.write_text(json.dumps(data))
        tmp.replace(p)  # atomic: other processes see the old or the new file, never half of one


def token_for(source_id: str) -> str | None:
    p = _tokens_path()
    try:
        v = json.loads(p.read_text()).get(source_id) if p.exists() else None
    except ValueError:
        return None
    return v[0] if v else None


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
        out, tokens = [], {}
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
                sid = f"{market.upper()}/{pid}/{_slug(store)}"
                token = it.get("immersive_product_page_token")
                if token:
                    tokens[sid] = token
                direct = it.get("link")
                out.append(Listing(
                    source=self.name, source_id=sid, title=it.get("title", ""),
                    url=direct or it.get("product_link", ""), price=_price(it), currency=cur,
                    shipping=_money(delivery) if delivery else None, marketplace=market.upper(),
                    item_country=market.upper(), condition=condition, condition_raw=cond, store=store,
                    seller=store, seller_type="unknown" if c2c else "business",
                    extra={"rating": it.get("rating"), "reviews": it.get("reviews"), "delivery": delivery,
                           "via_marketplace": c2c, "url_is_google": not direct,
                           "has_offers": bool(token)}))
        remember_tokens(tokens)
        return out

    def offers(self, token: str) -> list[dict]:
        """Shops selling this product, with direct links, price and shipping (1 SerpApi search)."""
        d = self._get({"engine": "google_immersive_product", "page_token": token})
        self.last_title = (d.get("product_results") or {}).get("title", "")
        out = []
        for s in (d.get("product_results") or {}).get("stores") or []:
            price = s.get("extracted_price")
            if price is None:
                price = _money(s.get("price"))
            ship = _money(s.get("shipping"))
            if ship is None and FREE.search(" ".join(map(str, s.get("details_and_offers") or []))):
                ship = 0.0
            out.append({"store": s.get("name", ""), "price": price, "shipping": ship,
                        "total": None if price is None or ship is None else round(price + ship, 2),
                        "link": s.get("link", ""), "details": s.get("details_and_offers") or []})
        return out

    def resolve(self, l: Listing) -> Listing:
        """Replace a Google link with the shop's own page (same shop if listed, else the cheapest)."""
        token = token_for(l.source_id)
        if not token:
            return l
        offers = [o for o in self.offers(token) if o["link"]]
        if not offers:
            return l
        mine = [o for o in offers if _slug(o["store"]) == _slug(l.store)]
        best = mine[0] if mine else min(offers, key=lambda o: (o["total"] is None, o["total"] or o["price"] or 0))
        l.url = best["link"]
        l.extra.update(url_is_google=False, offers=offers)
        if mine:
            if best["shipping"] is not None:
                l.shipping = best["shipping"]
        else:  # another shop is cheaper or the only one with a link
            l.store = l.seller = best["store"]
            l.price = best["price"] if best["price"] is not None else l.price
            l.shipping = best["shipping"]
        return l

    def details(self, source_id: str) -> Listing:
        token = token_for(source_id)
        if not token:
            raise LookupError(f"no cached offer token for {source_id}: run the search again")
        market = source_id.split("/", 1)[0]
        cur = GOOGLE.get(market, ("", "", "EUR"))[2]
        l = Listing(source=self.name, source_id=source_id, title="", url="", price=None, currency=cur,
                    marketplace=market, item_country=market, condition="new", seller_type="business",
                    extra={"url_is_google": True})
        self.resolve(l)
        l.title = l.title or getattr(self, "last_title", "")
        return l
