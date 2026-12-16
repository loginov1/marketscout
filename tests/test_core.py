"""Unit tests with fictional data only. Run: python -m unittest discover -s tests -t ."""
import math
import tempfile
import textwrap
import unittest
from pathlib import Path

from marketscout import config, guard, landed
from marketscout.fx import Rates
from marketscout.models import Listing
from marketscout.search import build_query, run
from marketscout.sources.ebay import EbaySource, condition_of, html_to_text
from marketscout.sources.serpapi import AmazonSource, GoogleShoppingSource

RATES = Rates("EUR", {"EUR": 1.0, "USD": 1.10, "GBP": 0.85, "CAD": 1.50})
CFG = config.load(Path("/nonexistent"))


def listing(**kw):
    base = dict(source="t", source_id="1", title="Widget", url="https://example.com/1", price=100.0,
                currency="EUR", shipping=0.0, item_country="DE")
    return Listing(**{**base, **kw})


class LandedTests(unittest.TestCase):
    def test_inside_eu_is_price_plus_shipping(self):
        L = landed.compute(listing(price=200, shipping=12), CFG["home"], CFG["import"], RATES)
        self.assertEqual(L.total, 212)
        self.assertFalse(L.is_import)
        self.assertFalse(L.estimated)

    def test_us_import_over_150_with_known_category(self):
        L = landed.compute(listing(price=550, currency="USD", shipping=55, item_country="US"),
                           CFG["home"], CFG["import"], RATES, category="laptop")
        base = 605 / 1.10
        self.assertAlmostEqual(L.vat, round(base * 0.21, 2), places=2)
        self.assertEqual(L.duty, 0)
        self.assertEqual(L.fees, 15)
        self.assertAlmostEqual(L.total, round(base * 1.21 + 15, 2), places=2)
        self.assertTrue(L.is_import)

    def test_unknown_category_is_flagged(self):
        L = landed.compute(listing(price=300, currency="GBP", item_country="GB"), CFG["home"],
                           CFG["import"], RATES, category="spaceship")
        self.assertTrue(L.estimated)
        self.assertTrue(any("unknown" in n for n in L.notes))

    def test_low_value_flat_duty(self):
        L = landed.compute(listing(price=33, currency="USD", item_country="US"), CFG["home"], CFG["import"], RATES)
        self.assertEqual(L.duty, 3.0)

    def test_ebay_import_charges_override(self):
        l = listing(price=110, currency="USD", item_country="US", extra={"import_charges": 33.0})
        L = landed.compute(l, CFG["home"], CFG["import"], RATES)
        self.assertAlmostEqual(L.total, 130.0, places=2)
        self.assertEqual(L.fees, 0)

    def test_unknown_shipping_is_estimate(self):
        L = landed.compute(listing(shipping=None), CFG["home"], CFG["import"], RATES)
        self.assertTrue(L.estimated)
        self.assertEqual(L.total, 100)

    def test_destination_outside_eu(self):
        home = {**CFG["home"], "country": "CH", "currency": "EUR"}
        L = landed.compute(listing(item_country="US"), home, CFG["import"], RATES)
        self.assertTrue(any("not modelled" in n for n in L.notes))


class EbayTests(unittest.TestCase):
    def test_condition_ids(self):
        self.assertEqual(condition_of(1000), "new")
        self.assertEqual(condition_of("2500"), "refurbished")
        self.assertEqual(condition_of(3000), "used")
        self.assertEqual(condition_of(7000), "parts")
        self.assertEqual(condition_of(None), "unknown")

    def test_summary_normalisation(self):
        src = EbaySource(CFG, RATES)
        it = {"itemId": "v1|111|0", "title": "Smartwatch 46 mm", "price": {"value": "250.00", "currency": "EUR"},
              "shippingOptions": [{"shippingCost": {"value": "9.90", "currency": "EUR"}},
                                  {"shippingCost": {"value": "4.50", "currency": "EUR"}}],
              "itemLocation": {"country": "DE", "city": "Example City"}, "conditionId": "3000",
              "condition": "Gebraucht", "seller": {"username": "example_seller", "feedbackPercentage": "99.5",
                                                   "feedbackScore": 120, "sellerAccountType": "INDIVIDUAL"},
              "buyingOptions": ["FIXED_PRICE"], "itemWebUrl": "https://www.ebay.de/itm/111?x=1"}
        l = src._summary(it, "DE")
        self.assertEqual((l.price, l.shipping, l.condition, l.seller_type), (250.0, 4.5, "used", "individual"))
        self.assertEqual(l.url, "https://www.ebay.de/itm/111")
        self.assertEqual(l.ref, "ebay:v1|111|0")

    def test_html_to_text(self):
        self.assertEqual(html_to_text("<p>Akku 99&nbsp;%</p><script>x()</script><br>Rechnung"), "Akku 99\xa0%\nRechnung")


class SerpApiTests(unittest.TestCase):
    def test_amazon_parsing(self):
        src = AmazonSource(CFG, RATES)
        src._get = lambda params: {"organic_results": [
            {"title": "Widget Pro (Reacondicionado)", "asin": "B000TEST01", "extracted_price": 89.99,
             "prime": True, "rating": 4.5, "reviews": 10}]}
        q = build_query(CFG, "widget", markets=["ES"])
        (l,) = src.search(q)
        self.assertEqual((l.price, l.shipping, l.condition), (89.99, 0.0, "refurbished"))
        self.assertEqual(l.url, "https://www.amazon.es/dp/B000TEST01")

    def test_google_shopping_price_string(self):
        src = GoogleShoppingSource(CFG, RATES)
        src._get = lambda params: {"shopping_results": [
            {"title": "Widget", "price": "1.299,00 €", "source": "Example Shop", "product_id": "9",
             "delivery": "Envío gratis", "link": "https://example.com/w"}]}
        (l,) = src.search(build_query(CFG, "widget", markets=["ES"]))
        self.assertEqual((l.price, l.shipping, l.store), (1299.0, 0.0, "Example Shop"))


PLUGIN = textwrap.dedent('''
    from marketscout.models import Listing
    from marketscout.sources.base import Source

    class Fake(Source):
        name = "fake"
        markets = ("ES", "US")
        def search(self, q):
            m = q.markets[0]
            return [Listing(source="fake", source_id=f"{m}{i}", title=t, url="https://example.com",
                            price=p, currency="EUR" if m == "ES" else "USD", shipping=0.0,
                            marketplace=m, item_country=m)
                    for i, (t, p) in enumerate([("Widget 46mm", 200.0), ("Widget strap", 10.0),
                                                ("Widget 46mm boxed", 260.0)])]

    class Broken(Source):
        name = "broken"
        def search(self, q):
            raise RuntimeError("boom")

    SOURCES = [Fake, Broken]
''')


class GoogleMarketplaceTest(unittest.TestCase):
    def test_marketplace_offers_are_not_shops(self):
        src = GoogleShoppingSource(CFG, RATES)
        src._get = lambda params: {"shopping_results": [
            {"title": "Widget casi nuevo", "extracted_price": 50, "source": "Wallapop", "product_id": "1"},
            {"title": "Widget precintado", "extracted_price": 60, "source": "Wallapop", "product_id": "2"},
            {"title": "Widget", "extracted_price": 90, "source": "Example Shop", "product_id": "3"}]}
        a, b, c = src.search(build_query(CFG, "widget", markets=["ES"]))
        self.assertEqual((a.condition, a.seller_type), ("used", "unknown"))
        self.assertEqual(b.condition, "new")
        self.assertEqual((c.condition, c.seller_type), ("new", "business"))


class AmazonPurchaseOptionsTest(unittest.TestCase):
    def test_purchase_options_and_first_order_shipping(self):
        src = AmazonSource(CFG, RATES)
        src._get = lambda params: {"organic_results": [
            {"title": "Widget", "asin": "B000TEST02", "purchase_options": [{"extracted_primary_price": 42.5}],
             "delivery": ["Entrega GRATIS en tu primer pedido"]}]}
        (l,) = src.search(build_query(CFG, "widget", markets=["ES"]))
        self.assertEqual((l.price, l.shipping), (42.5, None))


class SearchTests(unittest.TestCase):
    def test_plugins_filters_landed_and_errors(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "fake.py").write_text(PLUGIN)
            cfg = {**CFG, "plugins": {"paths": [d]}}
            q = build_query(cfg, "widget", markets=["ES", "US"], max_price=250)
            res, errors = run(cfg, q, sources=["fake", "broken"], exclude="strap", rates=RATES)
        titles = [(l.marketplace, l.title) for l in res]
        self.assertNotIn(("ES", "Widget strap"), titles)
        self.assertIn(("ES", "Widget 46mm"), titles)
        self.assertTrue(all(l.landed.total <= 250 for l in res))
        self.assertEqual(res, sorted(res, key=lambda l: l.landed.total))
        self.assertTrue(any(e.startswith("broken/") for e in errors))
        self.assertFalse(any(math.isnan(l.landed.total) for l in res))


class SummaryTests(unittest.TestCase):
    def test_drops_empty_fields_and_keeps_meaningful_zeros(self):
        l = listing(shipping=0.0, returns_days=0, image="https://example.com/i.jpg", seller_type="unknown")
        l.landed = landed.compute(l, CFG["home"], CFG["import"], RATES)
        d = l.summary()
        self.assertEqual(d["ref"], "t:1")
        self.assertEqual(d["shipping"], 0.0)       # free shipping, not unknown
        self.assertEqual(d["returns_days"], 0)     # no returns, not unknown
        for absent in ("image", "source", "source_id", "seller", "seller_type", "warranty", "auction"):
            self.assertNotIn(absent, d)
        self.assertEqual(d["landed"], {"total": 100.0, "currency": "EUR"})

    def test_unknown_shipping_is_absent_but_explained(self):
        l = listing(shipping=None)
        l.landed = landed.compute(l, CFG["home"], CFG["import"], RATES)
        d = l.summary()
        self.assertNotIn("shipping", d)
        self.assertTrue(d["landed"]["estimated"])
        self.assertIn("shipping unknown", d["landed"]["notes"])

    def test_import_keeps_converted_breakdown(self):
        l = listing(price=550, currency="USD", shipping=55, item_country="US")
        l.landed = landed.compute(l, CFG["home"], CFG["import"], RATES, category="laptop")
        ld = l.summary()["landed"]
        self.assertTrue(ld["is_import"])
        for k in ("price", "shipping", "vat", "fees"):
            self.assertIn(k, ld)
        self.assertNotIn("duty", ld)               # 0 % duty adds nothing

    def test_offers_cut_to_cheapest(self):
        offers = [{"store": f"S{i}", "price": p, "shipping": None, "total": None,
                   "link": f"https://example.com/{i}", "details": ["x"]}
                  for i, p in enumerate([30, 10, 20, 40, None])]
        l = listing(extra={"offers": offers, "url_is_google": False, "rating": None})
        d = l.summary(offers=2)
        self.assertEqual(d["extra"], {"offers": [
            {"store": "S1", "price": 10, "link": "https://example.com/1"},
            {"store": "S2", "price": 20, "link": "https://example.com/2"}]})

    def test_description_trimmed(self):
        d = listing(description="x" * 1000).summary(description_chars=50)
        self.assertEqual(len(d["description"]), 50)


class GuardTests(unittest.TestCase):
    def test_flags_personal_data(self):
        text = "contact someone@gmail.com\nhome 40.12345, -3.54321\nok user@example.com\nJane Example"  # pii-allow: fictional test data
        kinds = [f.kind for f in guard.scan_text(text, "x", denylist=["Jane Example"])]
        self.assertEqual(kinds, ["e-mail", "coordinates", "private denylist entry"])

    def test_marker_skips_line(self):
        self.assertEqual(guard.scan_text("someone@gmail.com pii-allow"), [])


if __name__ == "__main__":
    unittest.main()
