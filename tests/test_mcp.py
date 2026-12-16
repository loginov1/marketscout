"""MCP tool contract. Skipped when the optional mcp extra is not installed (as in CI)."""
import asyncio
import importlib.util
import unittest
from pathlib import Path

HAS_MCP = importlib.util.find_spec("mcp") is not None

OPEN_WORLD = {"search_listings": True, "plan_basket": True, "listing_details": True,
              "user_preferences": False, "landed_cost": False, "list_sources": False}


@unittest.skipUnless(HAS_MCP, "needs the mcp extra: pip install 'marketscout[mcp]'")
class ToolContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from marketscout.mcp_server import build_server
        cls.tools = {t.name: t for t in asyncio.run(build_server().list_tools())}

    def test_expected_tools(self):
        self.assertEqual(set(self.tools), set(OPEN_WORLD))

    def test_every_tool_is_annotated_read_only(self):
        for name, tool in self.tools.items():
            a = tool.annotations.model_dump(by_alias=True, exclude_none=True)
            with self.subTest(tool=name):
                self.assertTrue(a.get("title"))
                self.assertIs(a.get("readOnlyHint"), True)
                self.assertIs(a.get("openWorldHint"), OPEN_WORLD[name])
                self.assertNotIn("destructiveHint", a)  # meaningful only for tools that write

    def test_descriptions_present(self):
        for name, tool in self.tools.items():
            with self.subTest(tool=name):
                self.assertGreater(len(tool.description or ""), 40)

    def test_every_tool_publishes_an_output_schema(self):
        for name, tool in self.tools.items():
            schema = getattr(tool, "output_schema", None) or getattr(tool, "outputSchema", None)
            with self.subTest(tool=name):
                self.assertTrue(schema and schema.get("properties"))


@unittest.skipUnless(HAS_MCP, "needs the mcp extra: pip install 'marketscout[mcp]'")
class SchemaConformanceTests(unittest.TestCase):
    """The dicts the tools return must match the published schemas, key for key."""

    def rich_listing(self):
        from marketscout import config, landed
        from marketscout.fx import Rates
        from marketscout.models import Listing
        l = Listing(source="t", source_id="1", title="Widget", url="https://example.com/1", price=550.0,
                    currency="USD", shipping=55.0, marketplace="US", item_country="US", condition="used",
                    condition_raw="Pre-owned: like new", seller="shop", seller_type="business",
                    seller_rating=99.1, seller_reviews=1200, returns_days=30, warranty="1 year",
                    auction=True, auction_end="2026-12-31T10:00:00Z", distance_km=3.5, location="Town",
                    listed_at="2026-12-01", store="Store", description="d" * 500, image="https://example.com/i",
                    extra={"rating": 4.5, "offers": [{"store": "A", "price": 1.0, "shipping": 0.0, "total": 1.0,
                                                      "link": "https://example.com/a", "details": []}]})
        cfg = config.load(Path("/nonexistent"))
        rates = Rates("EUR", {"EUR": 1.0, "USD": 1.10})
        l.landed = landed.compute(l, cfg["home"], cfg["import"], rates, category="laptop")
        return l

    def check(self, typed_dict, value, exact):
        from pydantic import TypeAdapter
        TypeAdapter(typed_dict).validate_python(value, strict=False)
        declared = set(typed_dict.__annotations__)
        (self.assertEqual if exact else self.assertLessEqual)(set(value), declared)

    def test_summary_matches_listing_summary(self):
        from marketscout import schemas
        d = self.rich_listing().summary()
        self.check(schemas.ListingSummary, d, exact=False)
        self.check(schemas.LandedSummary, d["landed"], exact=False)

    def test_full_listing_matches_listing_full(self):
        from marketscout import schemas
        from dataclasses import asdict
        l = self.rich_listing()
        self.check(schemas.ListingFull, l.to_dict(), exact=True)
        self.check(schemas.Landed, asdict(l.landed), exact=True)


if __name__ == "__main__":
    unittest.main()
