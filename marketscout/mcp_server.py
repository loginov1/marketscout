"""MCP server (stdio) exposing marketscout to Claude Code, Claude Desktop and other MCP clients.

  pip install 'marketscout[mcp]'
  claude mcp add marketscout -- marketscout mcp
"""
from __future__ import annotations

from . import __version__, config, landed
from .fx import Rates
from .models import Listing
from .search import build_query, direct_links, run
from .sources import available

try:  # result shapes, published as output schemas; need the mcp extra (pydantic, typing_extensions)
    from . import schemas as S
except ImportError:
    S = None


INSTRUCTIONS = """\
Compare what things really cost delivered to the user's door (price + shipping + import VAT, duty
and fees, in the user's currency). Call user_preferences once and apply it. One product:
search_listings, then listing_details on the shortlist. Several items: plan_basket (fewer shops
win). Every tool only reads: nothing is bought or reserved. Searches spend the user's API quota:
filter with include/exclude instead of repeating broad searches."""


def _hints(title: str, open_world: bool):
    """Tool annotations. All tools only read, so destructiveHint and idempotentHint (meaningful
    only for tools that write) are left out. open_world: the tool reaches marketplaces whose
    content changes from call to call, as opposed to the user's own config."""
    from mcp.types import ToolAnnotations
    return ToolAnnotations.model_validate({"title": title, "readOnlyHint": True, "openWorldHint": open_world})


def build_server():
    try:  # MCP Python SDK 2.x renamed FastMCP to MCPServer
        from mcp.server.mcpserver import MCPServer as Server
    except ImportError:
        try:
            from mcp.server.fastmcp import FastMCP as Server
        except ImportError:
            raise SystemExit("The MCP server needs the extra: pip install 'marketscout[mcp]'")

    try:
        app = Server("marketscout", title="marketscout: landed-cost shopping search",
                     instructions=INSTRUCTIONS, version=__version__)
    except TypeError:  # SDK 1.x: no title/version arguments; set the version on the low-level server
        app = Server("marketscout", instructions=INSTRUCTIONS)
        app._mcp_server.version = __version__

    @app.tool(annotations=_hints("Search listings by landed cost", open_world=True))
    def search_listings(query: str, max_price: float | None = None, min_price: float | None = None,
                        condition: str = "any", markets: list[str] | None = None, far: bool = False,
                        sources: list[str] | None = None, include: str | None = None,
                        exclude: str | None = None, category: str | None = None, buy_now: bool = False,
                        top: int = 20, direct_links_for: int = 0) -> S.SearchResult:
        """Search marketplaces and return listings sorted by landed cost (price + shipping + import
        VAT/duty/fees into the user's country, in the user's currency).

        query: search words in the marketplace's language (run separate calls for other languages).
        markets: country codes of sites, e.g. ["ES","DE"]; default from the user's config.
        far: also search distant markets (UK/US/CA by default) where customs apply.
        condition: any | new | used | refurbished. category: duty category, e.g. phone, laptop.
        include/exclude: case-insensitive regex on titles (exclude accessories, parts, empty boxes).
        buy_now: fixed-price only; auction prices are current bids, not final prices.
        direct_links_for: resolve the shop's own page for the first N Google Shopping results (one
        API search each). Never hand users google.com/search links: they do not open outside Google.
        Results marked landed.estimated=true contain guesses (unknown shipping, clearance fee).
        Results are compact: an absent field is unknown or empty. top: results returned (raise it
        only when the first page is not enough). For description, returns policy, item specifics
        and all shop offers, call listing_details on the shortlist."""
        cfg = config.load()
        q = build_query(cfg, query, markets=markets, far=far, min_price=min_price, max_price=max_price,
                        condition=condition, extra={"buy_now": buy_now})
        res, errors = run(cfg, q, sources=sources, include=include, exclude=exclude, category=category)
        res = res[:top]
        errors += direct_links(cfg, res, direct_links_for)
        return {"markets": q.markets, "count": len(res), "errors": errors,
                "results": [l.summary() for l in res]}

    @app.tool(annotations=_hints("Plan a multi-item basket", open_world=True))
    def plan_basket(items: list[str], markets: list[str] | None = None, sources: list[str] | None = None,
                    condition: str = "new", extra_store_penalty: float | None = None,
                    default_shipping: float | None = None, plans: int = 3, direct_links_for: int = 10) -> S.BasketResult:
        """Best way to buy several items: searches each item, groups offers by shop and ranks plans.
        Fewer shops win (shipping paid once, one parcel) unless splitting saves more than
        extra_store_penalty per extra shop. Pack sizes in titles are respected (pack of 12 covers 4).

        items: "N x query | +REGEX | -REGEX", e.g. "4 x bombilla halógena G4 12V 10W | +G4 | -LED".
        Always give a +REGEX with the part code (socket, model) for consumables and spare parts.
        Returns plans (best first, plus the lowest-total plan) with lines, shops, shipping, direct links.
        Aggregators miss many specialist shops: also check those yourself and compare."""
        from . import basket
        cfg = config.load()
        bc = cfg.get("basket", {})
        its = [basket.parse_item(s) for s in items]
        results, errors = basket.search_items(cfg, its, markets=markets, sources=sources or bc.get("sources"),
                                              condition=condition)
        kw = dict(extra_store_penalty=bc.get("extra_store_penalty", 5.0) if extra_store_penalty is None
                  else extra_store_penalty,
                  default_shipping=bc.get("default_shipping", 4.95) if default_shipping is None
                  else default_shipping, max_stores=bc.get("max_stores", 3), top=plans)
        ps, errs = basket.plans_with_links(cfg, its, results, direct=direct_links_for, **kw)
        errors += errs
        return {"plans": [p.to_dict() for p in ps], "errors": errors}

    @app.tool(annotations=_hints("User's buying priorities", open_world=False))
    def user_preferences() -> S.Preferences:
        """The user's standing priorities for purchases (free text from their config). Apply them when
        choosing and ranking products, materials and shops."""
        return {"notes": list(config.load().get("preferences", {}).get("notes", []))}

    @app.tool(annotations=_hints("Full listing details", open_world=True))
    def listing_details(ref: str, category: str | None = None) -> S.ListingFull:
        """Full listing for a ref returned by search_listings ("source:id"): description text, return
        policy, seller type, eBay import charges. Use it on the shortlist to read warranty, battery
        health, receipts and defects stated by the seller."""
        cfg = config.load()
        rates = Rates(cfg["home"]["currency"])
        name, _, ident = ref.partition(":")
        l = available(cfg)[name](cfg, rates).details(ident)
        l.landed = landed.compute(l, cfg["home"], cfg["import"], rates, category)
        return l.to_dict(6000)

    # Closed world: a calculation over the user's config (FX rates come from the ECB reference feed).
    @app.tool(annotations=_hints("Landed cost calculator", open_world=False))
    def landed_cost(price: float, currency: str, origin_country: str, shipping: float = 0.0,
                    category: str | None = None) -> S.Landed:
        """Landed cost into the user's country for a price from origin_country (ISO code)."""
        cfg = config.load()
        l = Listing(source="manual", source_id="-", title="", url="", price=price, currency=currency,
                    shipping=shipping, item_country=origin_country)
        return landed.compute(l, cfg["home"], cfg["import"], Rates(cfg["home"]["currency"]), category).__dict__

    @app.tool(annotations=_hints("Available sources", open_world=False))
    def list_sources() -> list[S.SourceInfo]:
        """Available sources, their markets and whether they are enabled by default."""
        cfg = config.load()
        return [{"name": n, "description": c.description, "markets": list(c.markets),
                 "official": c.official, "default": n in cfg["search"]["sources"]}
                for n, c in available(cfg).items()]

    return app


def main():
    build_server().run()
