"""Shopping lists: find the most convenient way to buy several items.

Buying everything in one shop means one shipping fee, one parcel and one return address, so a plan
with fewer shops wins unless splitting saves more than `extra_store_penalty` per extra shop. Unknown
shipping is assumed to be `default_shipping` per shop and the plan is marked as an estimate.

Item syntax (CLI and MCP): "4 x halogen bulb G4 12V 10W | +G4 | -LED"
  - optional "N x" quantity prefix
  - "| +REGEX" the title must match, "| -REGEX" the title must not match
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from itertools import combinations
import math
import re

from .models import Listing
from .search import build_query, run

QTY = re.compile(r"^\s*(\d+)\s*[x×*]\s+", re.I)
PACK = [
    re.compile(r"\b(?:pack|paquete|lote|set|caja|bolsa|blister|multipack|packung|confezione)\s*(?:de|of|von|da|x)?\s*(\d{1,3})\b", re.I),
    re.compile(r"\b(\d{1,3})\s*(?:uds?|unidades|unid|piezas|pzs|pcs|pieces|stück|stk|pezzi|pièces|x)\b\.?", re.I),
    re.compile(r"\b(\d{1,3})\s*(?:bombillas|lámparas|lamparas|bulbs|lampen|lampadine|ampoules)\b", re.I),
]


@dataclass
class Item:
    query: str
    qty: int = 1
    include: str | None = None
    exclude: str | None = None

    @property
    def label(self) -> str:
        return f"{self.qty} x {self.query}" if self.qty > 1 else self.query


def parse_item(spec) -> Item:
    """'4 x foo | +G4 | -LED' or a dict {query, qty, include, exclude}."""
    if isinstance(spec, dict):
        return Item(query=spec["query"], qty=int(spec.get("qty") or 1), include=spec.get("include"),
                    exclude=spec.get("exclude"))
    head, *parts = [p.strip() for p in str(spec).split("|")]
    qty = 1
    m = QTY.match(head)
    if m:
        qty, head = int(m.group(1)), head[m.end():]
    mods: list[list[str]] = []          # [sign, regex]; a part without a sign continues the
    for part in parts:                  # previous regex: "-LED|R80" is one alternation
        if part[:1] in "+-" and part[1:].strip():
            mods.append([part[0], part[1:].strip()])
        elif mods and part:
            mods[-1][1] += "|" + part
    inc = [r for sign, r in mods if sign == "+"]
    exc = [r for sign, r in mods if sign == "-"]
    # several "+" filters must all match (lookaheads); several "-" filters drop on any match
    include = (f"(?:{inc[0]})" if len(inc) == 1 else "".join(f"(?=.*(?:{r}))" for r in inc)) or None
    return Item(query=head.strip(), qty=max(qty, 1), include=include,
                exclude="|".join(f"(?:{r})" for r in exc) or None)


def pack_size(title: str) -> int:
    """Units in a listing, from its title ("Pack de 12", "10 uds", "4 bombillas"); 1 if unstated."""
    for rx in PACK:
        m = rx.search(title or "")
        if m and 1 < int(m.group(1)) <= 500:
            return int(m.group(1))
    return 1


def store_key(l: Listing) -> str:
    """Who you pay and who ships: the shop for aggregators, the marketplace for Amazon,
    the seller for eBay and peer-to-peer plugins."""
    s = (l.store or "").strip()
    if l.source == "amazon" or re.match(r"amazon", s, re.I):
        return f"Amazon {l.marketplace or ''}".strip()
    if s:
        s = re.sub(r"^www\.|\s*-\s*seller$|\s+(españa|espana|spain|deutschland|france|italia)$", "", s, flags=re.I)
        return s.strip()
    if l.seller:
        return f"{l.source}: {l.seller}"
    return l.source


@dataclass
class Line:
    item: Item
    listing: Listing
    packs: int
    pack: int

    @property
    def unit_cost(self) -> float:
        """Price of one listing (pack) delivered, without the shop's shipping (counted per shop)."""
        L = self.listing.landed
        return L.total - (L.shipping or 0.0) if L else float(self.listing.price or 0)

    @property
    def cost(self) -> float:
        return round(self.unit_cost * self.packs, 2)

    def to_dict(self) -> dict:
        l = self.listing
        return {"item": self.item.label, "title": l.title, "store": store_key(l), "url": l.url, "ref": l.ref,
                "pack_size": self.pack, "packs": self.packs, "units": self.pack * self.packs,
                "price_each": round(self.unit_cost, 2), "cost": self.cost,
                "url_is_google": bool(l.extra.get("url_is_google"))}


@dataclass
class Plan:
    lines: list[Line]
    shipping: dict[str, float]
    shipping_estimated: list[str]
    missing: list[str] = field(default_factory=list)
    penalty: float = 0.0

    @property
    def stores(self) -> list[str]:
        return list(self.shipping)

    @property
    def items_cost(self) -> float:
        return round(sum(x.cost for x in self.lines), 2)

    @property
    def total(self) -> float:
        return round(self.items_cost + sum(self.shipping.values()), 2)

    @property
    def score(self) -> float:
        return self.total + self.penalty * max(len(self.stores) - 1, 0)

    def to_dict(self) -> dict:
        return {"stores": self.stores, "store_count": len(self.stores), "items_cost": self.items_cost,
                "shipping": self.shipping, "shipping_estimated_for": self.shipping_estimated,
                "total": self.total, "score": round(self.score, 2), "missing": self.missing,
                "lines": [x.to_dict() for x in self.lines]}


def _best_offers(item: Item, listings: list[Listing]) -> dict[str, Line]:
    """Cheapest line per store for one item (packs rounded up to cover the quantity)."""
    best: dict[str, Line] = {}
    for l in listings:
        if l.price is None or (l.landed and math.isnan(l.landed.total)):
            continue
        pack = pack_size(l.title)
        line = Line(item, l, packs=math.ceil(item.qty / pack), pack=pack)
        k = store_key(l)
        if k not in best or line.cost < best[k].cost:
            best[k] = line
    return best


def plan(items: list[Item], results: list[list[Listing]], extra_store_penalty: float = 5.0,
         default_shipping: float = 4.95, max_stores: int = 3, top: int = 3, pool: int = 14) -> list[Plan]:
    """Rank purchase plans. Each plan buys every item once, from the cheapest shop inside its shop set."""
    offers = [_best_offers(it, res) for it, res in zip(items, results)]

    def ship_of(store: str, lines: list[Line]) -> tuple[float, bool]:
        """One fee per shop: the highest quoted; if any line's shipping is unknown, assume at least
        the default (a free-shipping line says nothing about the other items' cost)."""
        known = [x.listing.landed.shipping for x in lines
                 if x.listing.landed and x.listing.landed.shipping is not None]
        if len(known) == len(lines):
            return max(known), False
        return max(known + [default_shipping]), True

    def build(stores: tuple[str, ...]) -> Plan:
        lines, missing = [], []
        for it, off in zip(items, offers):
            cands = [off[s] for s in stores if s in off]
            if cands:
                lines.append(min(cands, key=lambda x: x.cost))
            else:
                missing.append(it.label)
        used: dict[str, list[Line]] = {}
        for x in lines:
            used.setdefault(store_key(x.listing), []).append(x)
        shipping, est = {}, []
        for s, ls in used.items():
            fee, guess = ship_of(s, ls)
            shipping[s] = fee
            if guess:
                est.append(s)
        return Plan(lines, shipping, est, missing, extra_store_penalty)

    # shops worth combining: those covering many items, then the cheapest per item
    cover: dict[str, int] = {}
    for off in offers:
        for s in off:
            cover[s] = cover.get(s, 0) + 1
    cheapest = {min(off, key=lambda s: off[s].cost) for off in offers if off}
    ranked = sorted(cover, key=lambda s: (-cover[s], min(off[s].cost for off in offers if s in off)))
    candidates = list(dict.fromkeys(list(cheapest) + ranked))[:pool]

    plans: dict[tuple, Plan] = {}
    for k in range(1, min(max_stores, len(items)) + 1):
        for combo in combinations(candidates, k):
            p = build(combo)
            key = tuple(sorted(p.stores))
            if p.lines and key not in plans:
                plans[key] = p
    full = sorted((p for p in plans.values() if not p.missing), key=lambda p: (p.score, p.total))
    if full:
        out = full[:top]
        cheapest_full = min(full, key=lambda p: p.total)
        if cheapest_full not in out:
            out.append(cheapest_full)  # always show the lowest-total plan for comparison
        return out
    partial = sorted(plans.values(), key=lambda p: (len(p.missing), p.score))
    return partial[:top]


def search_items(cfg: dict, items: list[Item], markets=None, sources=None, condition="new",
                 category=None) -> tuple[list[list[Listing]], list[str]]:
    """One search per item (all sources, given markets), in parallel."""
    mk = markets or cfg.get("basket", {}).get("markets") or [cfg["home"]["country"]]

    def one(it: Item):
        q = build_query(cfg, it.query, markets=mk, condition=condition)
        return run(cfg, q, sources=sources, include=it.include, exclude=it.exclude, category=category)

    with ThreadPoolExecutor(max_workers=4) as ex:
        done = list(ex.map(one, items))
    errors = [f"{it.label}: {e}" for it, (_, errs) in zip(items, done) for e in errs]
    for it, (res, _) in zip(items, done):
        if not res:
            errors.append(f"{it.label}: no offers left after filters: rephrase the query the way shops "
                          f"title it (shape, finish, brand, code) or loosen +/- filters")
    return [r for r, _ in done], errors


def plans_with_links(cfg: dict, items: list[Item], results: list[list[Listing]], direct: int = 10,
                     **kw) -> tuple[list[Plan], list[str]]:
    """Rank plans, swap Google links in them for the shops' own pages (which also gives the real
    shipping), rank again; repeat while new plans appear and the link budget lasts."""
    from .search import direct_links
    plans, errors, budget = plan(items, results, **kw), [], direct
    for _ in range(5):
        need = list({id(x.listing): x.listing for p in plans for x in p.lines
                     if x.listing.extra.get("url_is_google") and x.listing.extra.get("has_offers")}.values())
        if not need or budget <= 0:
            break
        errors += direct_links(cfg, need, budget)
        budget -= min(len(need), budget)
        for l in need:
            l.extra["has_offers"] = False  # tried once
        plans = plan(items, results, **kw)
    return plans, errors
