"""Run a query across sources and markets in parallel, filter, add landed cost and sort."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import math
import re

from . import landed
from .fx import Rates
from .models import Listing
from .sources import Query, available


def build_query(cfg: dict, text: str, markets=None, far=False, **kw) -> Query:
    s, home = cfg["search"], cfg["home"]
    mk = list(markets or s["markets"]) + (list(s.get("far_markets", [])) if far else [])
    return Query(text=text, markets=list(dict.fromkeys(m.upper() for m in mk)), ship_to=home["country"],
                 postal_code=home.get("postal_code", ""), limit=kw.pop("limit", None) or s.get("limit", 50),
                 **kw)


def run(cfg: dict, q: Query, sources=None, include=None, exclude=None, category=None,
        sort="landed", rates=None) -> tuple[list[Listing], list[str]]:
    """Returns (listings, errors). Errors from one source never stop the others."""
    rates = rates or Rates(cfg["home"]["currency"])
    reg = available(cfg)
    names = sources or cfg["search"]["sources"]
    unknown = [n for n in names if n not in reg]
    errors = [f"unknown source {n!r} (available: {', '.join(reg)})" for n in unknown]
    jobs = []
    for n in names:
        if n in reg:
            src = reg[n](cfg, rates)
            for m in q.markets:
                if src.supports(m):
                    jobs.append((src, m))

    def one(job):
        src, m = job
        sub = Query(**{**q.__dict__, "markets": [m]})
        return src.search(sub)

    results: list[Listing] = []
    with ThreadPoolExecutor(max_workers=8) as ex:
        futures = {ex.submit(one, j): j for j in jobs}
        for f, (src, m) in futures.items():
            try:
                results += f.result()
            except Exception as e:  # one failing source/market must not sink the search
                errors.append(f"{src.name}/{m}: {e}")

    inc = re.compile(include, re.I) if include else None
    exc = re.compile(exclude, re.I) if exclude else None
    seen, out = set(), []
    for l in results:
        if l.ref in seen or (inc and not inc.search(l.title)) or (exc and exc.search(l.title)):
            continue
        if q.condition in ("new", "used", "refurbished") and l.condition not in (q.condition, "unknown"):
            continue  # sources without a server-side condition filter (Google Shopping, Amazon)
        seen.add(l.ref)
        try:
            l.landed = landed.compute(l, cfg["home"], cfg["import"], rates, category)
        except KeyError as e:
            errors.append(f"{l.ref}: {e}")
            continue
        t = l.landed.total
        if q.min_price is not None and not math.isnan(t) and t < q.min_price:
            continue
        if q.max_price is not None and (math.isnan(t) or t > q.max_price):
            continue
        out.append(l)

    key = {
        "landed": lambda l: (math.isnan(l.landed.total), l.landed.total if not math.isnan(l.landed.total) else 0),
        "price": lambda l: (l.landed.price,),
        "distance": lambda l: (l.distance_km is None, l.distance_km or 0),
        "newest": lambda l: tuple(-ord(c) for c in (l.listed_at or "")),
    }.get(sort)
    if key:
        out.sort(key=key)
    return out, errors


def direct_links(cfg: dict, listings: list[Listing], n: int, rates=None) -> list[str]:
    """Swap aggregator links (Google Shopping) for the shops' own pages on the first `n` listings
    that need it. Costs one API search per listing; returns errors."""
    if n <= 0:
        return []
    rates = rates or Rates(cfg["home"]["currency"])
    reg, errors, done = available(cfg), [], 0
    for l in listings:
        if done >= n:
            break
        if not l.extra.get("url_is_google") or not hasattr(reg.get(l.source), "resolve"):
            continue
        done += 1
        try:
            reg[l.source](cfg, rates).resolve(l)
            l.landed = landed.compute(l, cfg["home"], cfg["import"], rates)
        except Exception as e:
            errors.append(f"{l.ref}: direct link: {e}")
    return errors
