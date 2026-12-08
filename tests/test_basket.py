"""Basket planning and Google Shopping direct links, with fictional shops and prices."""
import os
import tempfile
import unittest
from pathlib import Path

from marketscout import basket, config, landed
from marketscout.fx import Rates
from marketscout.models import Listing
from marketscout.sources import serpapi

RATES = Rates("EUR", {"EUR": 1.0})
CFG = config.load(Path("/nonexistent"))


def offer(store, title, price, shipping=None, source="google_shopping"):
    l = Listing(source=source, source_id=f"ES/{store}/{title}", title=title, url=f"https://{store}.example/x",
                price=price, currency="EUR", shipping=shipping, marketplace="ES", item_country="ES",
                store=store if source == "google_shopping" else "")
    l.landed = landed.compute(l, CFG["home"], CFG["import"], RATES)
    return l


class ParseTests(unittest.TestCase):
    def test_item_syntax(self):
        it = basket.parse_item("4 x halogen bulb G4 12V 10W | +G4 | -LED")
        self.assertEqual((it.qty, it.query, it.include, it.exclude), (4, "halogen bulb G4 12V 10W", "(?:G4)", "(?:LED)"))

    def test_alternation_inside_a_filter(self):
        import re
        it = basket.parse_item("bulb E27 100W | +E-?27 | -LED|R90|horno")
        rx = re.compile(it.exclude, re.I)
        self.assertTrue(rx.search("Lampara Reflectora R90 E27 100W"))
        self.assertTrue(rx.search("Bombilla Horno E27"))
        self.assertFalse(rx.search("Bombilla estándar clara E27 100W"))

    def test_several_includes_must_all_match(self):
        import re
        it = basket.parse_item("bulb | +G9 | +60 ?W")
        rx = re.compile(it.include, re.I)
        self.assertTrue(rx.search("Halopin 60W G9"))
        self.assertFalse(rx.search("Halopin 40W G9"))

    def test_dict_item(self):
        it = basket.parse_item({"query": "x", "qty": 2})
        self.assertEqual(it.qty, 2)

    def test_pack_size(self):
        self.assertEqual(basket.pack_size("Paquete de 12 Bombillas Halógenas G4 12V 10W"), 12)
        self.assertEqual(basket.pack_size("Bombilla G4 10W, Lote de 5 Unidades"), 5)
        self.assertEqual(basket.pack_size("BROTOU 4 Piezas Bombilla Halógena G4"), 4)
        self.assertEqual(basket.pack_size("Bombilla halógena G4 12V 10W 2700K"), 1)
        self.assertEqual(basket.pack_size("Dicroica 230V 50W 38° GX5.3"), 1)


class PlanTests(unittest.TestCase):
    def setUp(self):
        self.items = [basket.parse_item(s) for s in ("a", "b", "c")]
        # shop One has everything; Two and Three are slightly cheaper per item
        self.results = [
            [offer("One", "A", 3.0, 4.5), offer("Two", "A", 1.0)],
            [offer("One", "B", 3.0, 4.5), offer("Three", "B", 1.0)],
            [offer("One", "C", 4.0, 4.5), offer("Two", "C", 3.0)],
        ]

    def test_one_shop_wins_when_split_saves_little(self):
        plans = basket.plan(self.items, self.results, extra_store_penalty=5, default_shipping=3)
        best = plans[0]
        self.assertEqual(best.stores, ["One"])
        self.assertEqual(best.total, 14.5)            # 10 items + 4.5 shipping, paid once
        cheapest = min(plans, key=lambda p: p.total)
        self.assertEqual(sorted(cheapest.stores), ["Three", "Two"])
        self.assertEqual(cheapest.total, 11.0)        # 5 items + 2 x 3 assumed shipping: saves 3.5 < 5
        self.assertEqual(sorted(cheapest.shipping_estimated), ["Three", "Two"])

    def test_split_wins_when_it_saves_enough(self):
        self.results[2].append(offer("Two", "C2", 0.5, 0.0))
        self.results[1].append(offer("Two", "B2", 0.5, 0.0))
        self.results[0].append(offer("Two", "A2", 0.5, 0.0))
        best = basket.plan(self.items, self.results, extra_store_penalty=5)[0]
        self.assertEqual(best.stores, ["Two"])
        self.assertEqual(best.total, 1.5)

    def test_penalty_zero_means_cheapest(self):
        best = basket.plan(self.items, self.results, extra_store_penalty=0, default_shipping=0)[0]
        self.assertEqual(best.total, 5.0)

    def test_packs_cover_quantity(self):
        items = [basket.parse_item("4 x g4 bulb")]
        res = [[offer("Shop", "Pack de 12 bombillas G4", 8.0, 0.0), offer("Shop", "Bombilla G4", 1.5, 0.0)]]
        line = basket.plan(items, res)[0].lines[0]
        self.assertEqual((line.pack, line.packs, line.cost), (1, 4, 6.0))
        res = [[offer("Shop", "Pack de 12 bombillas G4", 5.0, 0.0), offer("Shop", "Bombilla G4", 1.5, 0.0)]]
        line = basket.plan(items, res)[0].lines[0]
        self.assertEqual((line.pack, line.packs, line.cost), (12, 1, 5.0))

    def test_partial_coverage_reports_missing(self):
        items = [basket.parse_item(s) for s in ("a", "z")]
        plans = basket.plan(items, [[offer("One", "A", 1.0, 0.0)], []])
        self.assertEqual(plans[0].missing, ["z"])

    def test_amazon_counts_as_one_shop(self):
        a = offer("", "A", 2.0, 0.0, source="amazon")
        b = offer("Amazon.es - Seller", "B", 2.0, 0.0)
        self.assertEqual(basket.store_key(a), basket.store_key(b))


class FakeGoogle(serpapi.GoogleShoppingSource):
    def _get(self, params):
        if params["engine"] == "google_shopping":
            return {"shopping_results": [{
                "title": "Bombilla G9 60W", "extracted_price": 4.88, "source": "Shop Uno",
                "product_id": "42", "product_link": "https://www.google.com/search?ibp=oshop&prds=x",
                "immersive_product_page_token": "tok-42", "delivery": "Llega el 13 dic"}]}
        assert params["page_token"] == "tok-42"
        return {"product_results": {"title": "Bombilla G9 60W", "stores": [
            {"name": "Shop Uno", "extracted_price": 4.88, "shipping": "+ 4,50 €", "link": "https://uno.example/g9"},
            {"name": "Shop Dos", "extracted_price": 4.10, "shipping": "Gratis", "link": "https://dos.example/g9"}]}}


class DirectLinkTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = os.environ.get("XDG_CACHE_HOME")
        os.environ["XDG_CACHE_HOME"] = self.tmp.name

    def tearDown(self):
        if self.old is None:
            os.environ.pop("XDG_CACHE_HOME", None)
        else:
            os.environ["XDG_CACHE_HOME"] = self.old
        self.tmp.cleanup()

    def test_money(self):
        self.assertEqual(serpapi._money("+ 5,30 €"), 5.3)
        self.assertEqual(serpapi._money("Envío gratis"), 0.0)
        self.assertIsNone(serpapi._money("Envío gratis en tu primer pedido"))
        self.assertIsNone(serpapi._money("Llega el 13 dic"))

    def test_google_link_resolves_to_same_shop(self):
        from marketscout.sources import Query
        src = FakeGoogle(CFG, RATES)
        (l,) = src.search(Query(text="g9", markets=["ES"]))
        self.assertTrue(l.extra["url_is_google"])
        self.assertIsNone(l.shipping)                 # a delivery date is not a price
        src.resolve(l)
        self.assertEqual((l.url, l.shipping, l.store), ("https://uno.example/g9", 4.5, "Shop Uno"))
        self.assertFalse(l.extra["url_is_google"])

    def test_details_from_cached_token(self):
        from marketscout.sources import Query
        src = FakeGoogle(CFG, RATES)
        (l,) = src.search(Query(text="g9", markets=["ES"]))
        d = src.details(l.source_id)                  # store unknown: cheapest delivered offer
        self.assertEqual((d.url, d.price, d.shipping), ("https://dos.example/g9", 4.10, 0.0))
        self.assertEqual(d.title, "Bombilla G9 60W")


if __name__ == "__main__":
    unittest.main()
