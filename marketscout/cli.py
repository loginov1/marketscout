"""Command line: marketscout search | basket | details | sources | landed | secrets | config | guard | mcp."""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

from . import __version__, config, secrets
from .fx import Rates
from .models import Listing
from .search import build_query, direct_links, run
from .sources import available


def _row(l: Listing) -> str:
    L = l.landed
    tot = "      ?" if math.isnan(L.total) else f"{L.total:7.2f}"
    ship = ("pickup" if l.extra.get("pickup") else "ship ?" if L.shipping is None
            else "free" if L.shipping == 0 else f"+{L.shipping:.0f}")
    imp = f" +imp {L.vat + L.duty + L.fees:.0f}" if L.is_import else ""
    est = "~" if L.estimated else " "
    seller = {"business": "shop", "individual": "priv"}.get(l.seller_type, "")
    rating = f"{l.seller_rating:.0f}%" if l.seller_rating is not None else ""
    ret = {None: "", 0: " no-ret"}.get(l.returns_days, f" ret{l.returns_days}d")
    dist = f" {l.distance_km:.0f}km" if l.distance_km is not None else ""
    auc = " [auction]" if l.auction else ""
    origin = l.item_country or l.marketplace
    store = f"[{l.store[:18]}] " if l.store else ""
    return (f"{est}{tot} {L.currency}  {ship:<7}{imp:<10} {l.condition[:5]:<5} {origin:<2} "
            f"{l.source[:10]:<10} {seller:<4} {rating:<4}{ret}{dist}  {store}{l.title[:70]}{auc}\n"
            f"{'':12}{l.url}  [{l.ref}]")


def cmd_search(a, cfg):
    q = build_query(cfg, a.query, markets=a.markets.split(",") if a.markets else None, far=a.far,
                    min_price=a.min, max_price=a.max, condition=a.condition, limit=a.limit,
                    extra={"sort": a.sort if a.sort in ("price", "newest") else None, "buy_now": a.buy_now})
    res, errors = run(cfg, q, sources=a.sources.split(",") if a.sources else None, include=a.include,
                      exclude=a.exclude, category=a.category, sort=a.sort)
    res = res[: a.top] if a.top else res
    errors += direct_links(cfg, res, a.direct)
    if a.json:
        json.dump({"query": q.__dict__, "results": [l.to_dict(400) for l in res], "errors": errors},
                  sys.stdout, ensure_ascii=False, indent=1, default=str)
        print()
    else:
        for l in res:
            print(_row(l))
        print(f"— {len(res)} results ({', '.join(q.markets)}); ~ = includes estimates", file=sys.stderr)
    for e in errors:
        print("warning:", e, file=sys.stderr)
    return 0 if res or not errors else 1


def _plan_text(i: int, p, cur: str, label: str) -> str:
    out = [f"{label} — {cur} {p.total:.2f}  ({len(p.stores)} shop{'s' if len(p.stores) > 1 else ''}: "
           f"items {p.items_cost:.2f} + shipping {sum(p.shipping.values()):.2f}"
           f"{' ~estimated for ' + ', '.join(p.shipping_estimated) if p.shipping_estimated else ''})"]
    if p.missing:
        out.append(f"   MISSING: {', '.join(p.missing)}")
    for x in p.lines:
        d = x.to_dict()
        pack = f" (pack of {d['pack_size']} x{d['packs']})" if d["pack_size"] > 1 else (
            f" x{d['packs']}" if d["packs"] > 1 else "")
        out.append(f"   {d['cost']:7.2f}  {d['item'][:28]:<28} [{d['store'][:22]}] {d['title'][:60]}{pack}\n"
                   f"            {d['url']}{'  (google page: run with --direct)' if d['url_is_google'] else ''}")
    return "\n".join(out)


def cmd_basket(a, cfg):
    from . import basket
    bc = cfg.get("basket", {})
    items = [basket.parse_item(s) for s in a.items]
    results, errors = basket.search_items(cfg, items, markets=a.markets.split(",") if a.markets else None,
                                          sources=a.sources.split(",") if a.sources else bc.get("sources"),
                                          condition=a.condition, category=a.category)
    penalty = bc.get("extra_store_penalty", 5.0) if a.penalty is None else a.penalty
    ship = bc.get("default_shipping", 4.95) if a.shipping is None else a.shipping
    plans, errs = basket.plans_with_links(cfg, items, results, direct=a.direct, extra_store_penalty=penalty,
                                          default_shipping=ship, top=a.plans,
                                          max_stores=a.max_stores or bc.get("max_stores", 3))
    errors += errs
    cur = cfg["home"]["currency"]
    if a.json:
        json.dump({"items": [i.__dict__ for i in items], "extra_store_penalty": penalty,
                   "default_shipping": ship, "plans": [p.to_dict() for p in plans], "errors": errors},
                  sys.stdout, ensure_ascii=False, indent=1, default=str)
        print()
    else:
        cheapest = min((p.total for p in plans if not p.missing), default=None)
        for i, p in enumerate(plans, 1):
            tag = "BEST" if i == 1 else ("cheapest" if p.total == cheapest else f"#{i}")
            print(_plan_text(i, p, cur, f"[{tag}]"), end="\n\n")
        print(f"— {len(plans)} plans; one more shop must save > {penalty:g} {cur} to win; "
              f"unknown shipping assumed {ship:g} {cur}/shop", file=sys.stderr)
    for e in errors:
        print("warning:", e, file=sys.stderr)
    return 0 if plans else 1


def cmd_details(a, cfg):
    rates = Rates(cfg["home"]["currency"])
    src_name, _, ident = a.ref.partition(":")
    src = available(cfg)[src_name](cfg, rates)
    l = src.details(ident)
    from . import landed
    l.landed = landed.compute(l, cfg["home"], cfg["import"], rates, a.category)
    json.dump(l.to_dict(a.chars), sys.stdout, ensure_ascii=False, indent=1, default=str)
    print()
    return 0


def cmd_sources(a, cfg):
    enabled = set(cfg["search"]["sources"])
    for name, cls in available(cfg).items():
        missing = [s for s in cls.secrets if not secrets.get(s, cfg, required=False)]
        state = "missing " + ", ".join(missing) if missing else "ready"
        flag = "*" if name in enabled else " "
        off = "" if cls.official else "  [unofficial plugin]"
        print(f"{flag} {name:<16} {state:<34} {cls.description}{off}")
    print("* = enabled by default ([search] sources in config)", file=sys.stderr)
    return 0


def cmd_landed(a, cfg):
    from . import landed
    l = Listing(source="manual", source_id="-", title="", url="", price=a.price, currency=a.currency,
                shipping=a.shipping, item_country=a.origin)
    json.dump(landed.compute(l, cfg["home"], cfg["import"], Rates(cfg["home"]["currency"]), a.category).__dict__,
              sys.stdout, ensure_ascii=False, indent=1)
    print()
    return 0


def cmd_secrets(a, cfg):
    if a.action == "set":
        where = secrets.set_interactive(a.name)
        print(f"stored in {where}")
    else:
        for n in secrets.KNOWN:
            print(f"{n:<20} {'set' if secrets.get(n, cfg, required=False) else 'missing'}")
    return 0


def cmd_config(a, cfg):
    p = config.path()
    if a.action == "path":
        print(p)
    elif a.action == "init":
        if p.exists():
            raise SystemExit(f"{p} already exists")
        p.parent.mkdir(parents=True, exist_ok=True)
        example = Path(__file__).resolve().parents[1] / "examples" / "config.example.toml"
        p.write_text(example.read_text() if example.exists() else "")
        print(f"created {p}: edit [home] first")
    else:
        json.dump(cfg, sys.stdout, ensure_ascii=False, indent=1)
        print()
    return 0


def cmd_guard(a, cfg):
    from . import guard
    return guard.main(a.paths, staged=a.staged)


def cmd_mcp(a, cfg):
    from . import mcp_server
    mcp_server.main()
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="marketscout", description=__doc__)
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("search", help="search all enabled sources")
    s.add_argument("query")
    s.add_argument("--sources", help="comma list, e.g. ebay,amazon (default: config)")
    s.add_argument("--markets", help="comma list of countries, e.g. ES,DE,US (default: config)")
    s.add_argument("--far", action="store_true", help="also search far markets (config: GB, US, CA)")
    s.add_argument("--min", type=float)
    s.add_argument("--max", type=float, help="max landed total in your currency")
    s.add_argument("--condition", choices=("any", "new", "used", "refurbished"), default="any")
    s.add_argument("--category", help="duty category for imports: phone, laptop, smartwatch…")
    s.add_argument("--buy-now", action="store_true", help="fixed-price listings only (no auctions)")
    s.add_argument("--include", help="regex the title must match")
    s.add_argument("--exclude", help="regex that drops a title (accessories, parts…)")
    s.add_argument("--sort", choices=("landed", "price", "distance", "newest", "relevance"), default="landed")
    s.add_argument("--limit", type=int, help="results per source and market")
    s.add_argument("--top", type=int, help="show only the first N")
    s.add_argument("--direct", type=int, default=0, metavar="N",
                   help="resolve shop links for the first N aggregator results (1 API search each)")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_search)

    b = sub.add_parser("basket", help="best way to buy several items: fewest shops, shipping paid once")
    b.add_argument("items", nargs="+", help='e.g. "4 x halogen G4 12V 10W | +G4 | -LED"')
    b.add_argument("--sources", help="comma list (default: config); google_shopping finds most shops")
    b.add_argument("--markets", help="comma list (default: [basket] markets or your home country)")
    b.add_argument("--condition", choices=("any", "new", "used", "refurbished"), default="new")
    b.add_argument("--category")
    b.add_argument("--penalty", type=float, help="cost of each extra shop (default: config, 5)")
    b.add_argument("--shipping", type=float, help="assumed shipping per shop when unknown (default 4.95)")
    b.add_argument("--max-stores", type=int)
    b.add_argument("--plans", type=int, default=3, help="plans to show")
    b.add_argument("--direct", type=int, default=10, metavar="N",
                   help="resolve up to N shop links in the plans shown (default 10; 0 = none)")
    b.add_argument("--json", action="store_true")
    b.set_defaults(fn=cmd_basket)

    d = sub.add_parser("details", help="full listing: description, returns, import charges")
    d.add_argument("ref", help="source:id as printed by search, e.g. ebay:v1|1234|0")
    d.add_argument("--category")
    d.add_argument("--chars", type=int, default=4000, help="description characters to print")
    d.set_defaults(fn=cmd_details)

    sub.add_parser("sources", help="list sources and whether their keys are set").set_defaults(fn=cmd_sources)

    l = sub.add_parser("landed", help="landed cost of a price from a given origin")
    l.add_argument("price", type=float)
    l.add_argument("currency")
    l.add_argument("origin", help="country the item ships from, e.g. US")
    l.add_argument("--shipping", type=float, default=0.0)
    l.add_argument("--category")
    l.set_defaults(fn=cmd_landed)

    k = sub.add_parser("secrets", help="store or check API keys (never printed)")
    k.add_argument("action", choices=("set", "check"))
    k.add_argument("name", nargs="?", choices=tuple(secrets.KNOWN))
    k.set_defaults(fn=cmd_secrets)

    c = sub.add_parser("config", help="show, locate or create your config")
    c.add_argument("action", choices=("show", "path", "init"), nargs="?", default="show")
    c.set_defaults(fn=cmd_config)

    g = sub.add_parser("guard", help="scan the repository for personal data (pre-commit)")
    g.add_argument("paths", nargs="*")
    g.add_argument("--staged", action="store_true")
    g.set_defaults(fn=cmd_guard)

    sub.add_parser("mcp", help="run the MCP server (stdio); needs marketscout[mcp]").set_defaults(fn=cmd_mcp)

    a = p.parse_args(argv)
    if a.cmd == "secrets" and a.action == "set" and not a.name:
        p.error("secrets set needs a name")
    cfg = config.load()
    try:
        return a.fn(a, cfg)
    except secrets.MissingSecret as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
