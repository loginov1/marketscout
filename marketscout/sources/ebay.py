"""eBay through the official Browse API (application token, client-credentials grant).

Get keys at https://developer.ebay.com → Application Keysets → Production. Production keys stay
disabled until you either subscribe to Marketplace Account Deletion notifications or apply for the
exemption ("I do not persist eBay data"), which fits this read-only tool.
"""
from __future__ import annotations

import base64
import html
import re
import time

from .. import http, secrets
from ..models import Listing
from .base import Query, Source

TOKEN_URL = "https://api.ebay.com/identity/v1/oauth2/token"
API = "https://api.ebay.com/buy/browse/v1"
SCOPE = "https://api.ebay.com/oauth/api_scope"
MARKETPLACES = {  # country -> (marketplace id, currency, site domain)
    "ES": ("EBAY_ES", "EUR"), "DE": ("EBAY_DE", "EUR"), "FR": ("EBAY_FR", "EUR"),
    "IT": ("EBAY_IT", "EUR"), "NL": ("EBAY_NL", "EUR"), "AT": ("EBAY_AT", "EUR"),
    "IE": ("EBAY_IE", "EUR"), "BE": ("EBAY_FRBE", "EUR"), "GB": ("EBAY_GB", "GBP"),
    "US": ("EBAY_US", "USD"), "CA": ("EBAY_ENCA", "CAD"), "CH": ("EBAY_CH", "CHF"),
    "PL": ("EBAY_PL", "PLN"), "AU": ("EBAY_AU", "AUD"),
}
CONDITION_FILTER = {
    "new": "conditionIds:{1000|1500}",
    "refurbished": "conditionIds:{2000|2010|2020|2030|2500}",
    "used": "conditions:{USED}",
}
SORT = {"price": "price", "newest": "newlyListed"}


def condition_of(condition_id) -> str:
    try:
        c = int(condition_id)
    except (TypeError, ValueError):
        return "unknown"
    if c in (1000, 1500, 1750):
        return "new"
    if 2000 <= c < 3000:
        return "refurbished"
    if 3000 <= c < 7000:
        return "used"
    if c == 7000:
        return "parts"
    return "unknown"


def _amount(d):
    try:
        return float(d["value"]), d.get("currency")
    except (KeyError, TypeError, ValueError):
        return None, None


def html_to_text(s: str) -> str:
    s = re.sub(r"(?is)<(script|style).*?</\1>", " ", s or "")
    s = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</div>", "\n", s)
    s = html.unescape(re.sub(r"<[^>]+>", " ", s))
    return re.sub(r"[ \t\r\f\v]+", " ", re.sub(r"\n\s*\n+", "\n", s)).strip()


class EbaySource(Source):
    name = "ebay"
    description = "eBay Browse API: active listings on eBay sites in Europe, UK, US, Canada, Australia"
    secrets = ("ebay_client_id", "ebay_client_secret")
    markets = tuple(MARKETPLACES)

    _token: tuple[str, float] | None = None

    def token(self) -> str:
        if self._token and self._token[1] > time.time() + 60:
            return self._token[0]
        cid = secrets.get("ebay_client_id", self.cfg)
        sec = secrets.get("ebay_client_secret", self.cfg)
        auth = base64.b64encode(f"{cid}:{sec}".encode()).decode()
        body = f"grant_type=client_credentials&scope={SCOPE}".encode()
        d = http.get_json(TOKEN_URL, data=body, headers={
            "Authorization": "Basic " + auth, "Content-Type": "application/x-www-form-urlencoded"})
        EbaySource._token = (d["access_token"], time.time() + int(d.get("expires_in", 7200)))
        return d["access_token"]

    def _headers(self, market: str, ship_to: str, postal_code: str = "") -> dict:
        ctx = f"contextualLocation=country={ship_to}" + (f",zip={postal_code}" if postal_code else "")
        return {"Authorization": "Bearer " + self.token(),
                "X-EBAY-C-MARKETPLACE-ID": MARKETPLACES[market][0],
                "X-EBAY-C-ENDUSERCTX": ctx}

    def search(self, q: Query) -> list[Listing]:
        out = []
        home_cur = self.cfg["home"]["currency"]
        for market in q.markets:
            market = market.upper()
            if market not in MARKETPLACES:
                continue
            cur = MARKETPLACES[market][1]
            filters = [f"deliveryCountry:{q.ship_to}"]
            if q.extra.get("buy_now"):
                filters.append("buyingOptions:{FIXED_PRICE}")
            if q.condition in CONDITION_FILTER:
                filters.append(CONDITION_FILTER[q.condition])
            if q.min_price is not None or q.max_price is not None:
                lo = self.rates.convert(q.min_price, home_cur, cur) if q.min_price is not None else None
                hi = self.rates.convert(q.max_price, home_cur, cur) if q.max_price is not None else None
                filters += [f"price:[{'' if lo is None else round(lo)}..{'' if hi is None else round(hi)}]",
                            f"priceCurrency:{cur}"]
            params = {"q": q.text, "limit": min(q.limit, 200), "filter": ",".join(filters)}
            if q.extra.get("sort") in SORT:
                params["sort"] = SORT[q.extra["sort"]]
            d = http.get_json(API + "/item_summary/search", params,
                              self._headers(market, q.ship_to, q.postal_code))
            out += [self._summary(it, market) for it in d.get("itemSummaries", [])]
        return out

    def _summary(self, it: dict, market: str) -> Listing:
        price, cur = _amount(it.get("price"))
        if price is None and it.get("currentBidPrice"):
            price, cur = _amount(it["currentBidPrice"])
        ship_costs = [_amount(o.get("shippingCost")) for o in it.get("shippingOptions", [])]
        ship_costs = [c for c in ship_costs if c[0] is not None]
        ship, ship_cur = min(ship_costs) if ship_costs else (None, None)
        seller = it.get("seller") or {}
        loc = it.get("itemLocation") or {}
        return Listing(
            source=self.name, source_id=it["itemId"], title=it.get("title", ""),
            url=(it.get("itemWebUrl") or "").split("?")[0], price=price, currency=cur, shipping=ship,
            marketplace=market, item_country=loc.get("country", ""),
            condition=condition_of(it.get("conditionId")), condition_raw=it.get("condition", ""),
            seller=seller.get("username", ""),
            seller_type={"BUSINESS": "business", "INDIVIDUAL": "individual"}.get(
                seller.get("sellerAccountType", ""), "unknown"),
            seller_rating=float(seller["feedbackPercentage"]) if seller.get("feedbackPercentage") else None,
            seller_reviews=seller.get("feedbackScore"),
            auction="AUCTION" in it.get("buyingOptions", []), auction_end=it.get("itemEndDate", ""),
            location=loc.get("city", "") or loc.get("postalCode", ""),
            listed_at=it.get("itemCreationDate", ""), image=(it.get("image") or {}).get("imageUrl", ""),
            extra={"shipping_currency": ship_cur} if ship_cur else {})

    def details(self, source_id: str) -> Listing:
        ship_to = self.cfg["home"]["country"]
        market, _, ident = source_id.rpartition("@") if "@" in source_id else ("ES", "", source_id)
        headers = self._headers(market if market in MARKETPLACES else "ES", ship_to,
                                self.cfg["home"].get("postal_code", ""))
        if ident.isdigit():
            it = http.get_json(API + "/item/get_item_by_legacy_id", {"legacy_item_id": ident}, headers)
        else:
            it = http.get_json(API + "/item/" + ident.replace("|", "%7C"), None, headers)
        lst = self._summary(it, market if market in MARKETPLACES else "")
        rt = it.get("returnTerms") or {}
        if rt.get("returnsAccepted") is False:
            lst.returns_days = 0
        elif rt.get("returnPeriod"):
            p = rt["returnPeriod"]
            lst.returns_days = int(p.get("value", 0)) * (30 if p.get("unit") == "MONTH" else 1)
        lst.description = html_to_text(it.get("description") or it.get("shortDescription") or "")[:8000]
        for o in it.get("shippingOptions", []):
            amt, cur = _amount(o.get("importCharges"))
            if amt is not None:
                lst.extra.update(import_charges=amt, import_charges_currency=cur)
                break
        aspects = {a.get("name"): a.get("value") for a in it.get("localizedAspects", []) if a.get("name")}
        if aspects:
            lst.extra["aspects"] = aspects
        return lst
