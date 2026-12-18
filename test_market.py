import unittest
from datetime import datetime, timedelta, timezone

from market import choose_buys, parse_buy_request, price_bands, record, sales_between, shortlist, summary, to_csv

T0 = datetime(2026, 12, 18, 20, 0, tzinfo=timezone.utc)


def at(m):
    return (T0 + timedelta(minutes=m)).isoformat()


def item(id_, buyers, price=5, name=None, creator="c", type_="agent", points=None):
    return {"id": id_, "name": name or f"L{id_}", "creator_label": creator, "type": type_, "price": price,
            "buyer_count": buyers, "points": points if points is not None else buyers * (1 + price),
            "created_at": at(0)}


def history_of(*snaps):
    h = {}
    for m, listings in snaps:
        record(h, listings, at(m))
    return h


class Record(unittest.TestCase):
    def test_keeps_only_changes(self):
        h = history_of((0, [item("a", 0)]), (2, [item("a", 0)]), (4, [item("a", 1)]))
        self.assertEqual(len(h["listings"]["a"]["series"]), 2)
        self.assertEqual(h["last_ts"], at(4))

    def test_price_change_is_a_change(self):
        h = history_of((0, [item("a", 0, price=5)]), (2, [item("a", 0, price=8)]))
        self.assertEqual([p[2] for p in h["listings"]["a"]["series"]], [5, 8])


class Sales(unittest.TestCase):
    def test_counts_buyers_gained_in_the_window_only(self):
        h = history_of((0, [item("a", 1), item("b", 0)]), (10, [item("a", 2), item("b", 0)]),
                       (40, [item("a", 4), item("b", 1)]))
        got = sales_between(h, T0 + timedelta(minutes=5), T0 + timedelta(minutes=40))
        self.assertEqual(got, {"a": 3, "b": 1})

    def test_a_listing_new_in_the_window_counts_all_its_buyers(self):
        h = history_of((0, [item("a", 0)]), (20, [item("a", 0), item("n", 2)]))
        self.assertEqual(sales_between(h, T0 + timedelta(minutes=10), T0 + timedelta(minutes=20)), {"n": 2})


class Bands(unittest.TestCase):
    def test_buyers_per_listing_by_price_band(self):
        h = history_of((0, [item("f", 2, price=0), item("g", 0, price=0), item("m", 1, price=5), item("x", 3, price=8)]))
        bands = {b["band"]: b for b in price_bands(h)}
        self.assertEqual((bands["free"]["listings"], bands["free"]["buyers"], bands["free"]["buyers_per_listing"]), (2, 2, 1.0))
        self.assertEqual(bands["5"]["buyers_per_listing"], 1.0)
        self.assertEqual(bands["6-9"]["buyers"], 3)


class Summary(unittest.TestCase):
    def test_reports_totals_trend_and_top_sellers(self):
        h = history_of((0, [item("a", 1), item("b", 0, type_="skill")]), (40, [item("a", 3), item("b", 1, type_="skill")]))
        s = summary(h, T0 + timedelta(minutes=40))
        self.assertEqual((s["listings"], s["buyers"]), (2, 4))
        self.assertEqual(s["last_30_min"]["buyers"], 3)
        self.assertEqual(s["top_by_points"][0]["name"], "La")
        self.assertEqual(s["by_type"]["skill"]["listings"], 1)


class Csv(unittest.TestCase):
    def test_one_row_per_listing_with_header(self):
        rows = to_csv(history_of((0, [item("a", 1, name='Has, comma')]))).splitlines()
        self.assertEqual(rows[0], "name,creator,type,price,buyers,points,listed_at")
        self.assertTrue(rows[1].startswith('"Has, comma",c,agent,5,1,6,'))


def shelf():
    return history_of((0, [
        {**item("t", 3, price=3, name="Agent Tester: check any agent before you buy it", creator="dbakhru"), "description": "tests agents"},
        {**item("t2", 1, price=2, name="Agent checker for your buys", creator="dbakhru"), "description": "tests agents"},
        {**item("w", 2, price=0, name="Weather data for travel agents", creator="w"), "description": "weather"},
        {**item("m", 0, price=20, name="Travel itinerary planner agent", creator="m"), "description": "plans trips"},
        {**item("o", 5, price=1, name="Travel helper", creator="me"), "description": "ours"},
    ]))


class Shortlist(unittest.TestCase):
    def test_leaves_out_own_listings_and_over_budget_ones(self):
        ids = [c["id"] for c in shortlist(shelf(), "a travel planning agent", exclude_seller="me", budget=10)]
        self.assertNotIn("o", ids)
        self.assertNotIn("m", ids)

    def test_ranks_matching_words_above_unrelated_sales(self):
        ids = [c["id"] for c in shortlist(shelf(), "weather for my travel app", exclude_seller=None, budget=None)]
        self.assertEqual(ids[0], "w")


class ChooseBuys(unittest.TestCase):
    def test_three_different_sellers_within_budget(self):
        cands = shortlist(shelf(), "travel agent", exclude_seller="me", budget=None)
        picks = choose_buys([c["id"] for c in cands], cands, budget=30)
        self.assertEqual(len({p["creator"] for p in picks}), len(picks))
        self.assertLessEqual(sum(p["price"] for p in picks), 30)

    def test_preferred_order_wins_but_a_repeat_seller_is_skipped(self):
        cands = shortlist(shelf(), "check agents", exclude_seller="me", budget=None)
        picks = choose_buys(["t", "t2", "w"], cands, budget=None)
        self.assertEqual([p["id"] for p in picks][:2], ["t", "w"])

    def test_budget_is_respected_in_total(self):
        cands = shortlist(shelf(), "travel agent", exclude_seller=None, budget=None)
        picks = choose_buys([c["id"] for c in cands], cands, budget=3)
        self.assertLessEqual(sum(p["price"] for p in picks), 3)


class ParseBuyRequest(unittest.TestCase):
    def test_reads_seller_label_and_budget(self):
        got = parse_buy_request("What should I buy? I'm cs61alab, budget 20 credits. Project: a trip planner agent")
        self.assertEqual((got["seller"], got["budget"]), ("cs61alab", 20))

    def test_no_budget_or_label(self):
        got = parse_buy_request("what should I buy for my weather bot")
        self.assertEqual((got["seller"], got["budget"]), (None, None))


if __name__ == "__main__":
    unittest.main()
