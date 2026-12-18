import math
import unittest
from datetime import datetime, timedelta, timezone

from pricing import detect_kind, estimate_b, optimal_price, paid_per_sale, recommend

NOW = datetime(2026, 12, 18, 23, 0, tzinfo=timezone.utc)  # 3 PM PST, 3h after the market opened


def listing(name, price, buyers, kind="agent", hours=3.0, description="", paid=None):
    paid = price if paid is None else paid
    return {
        "name": name,
        "description": description,
        "type": kind,
        "price": price,
        "buyer_count": buyers,
        "points": buyers + buyers * paid,
        "creator_label": "someone",
        "created_at": (NOW - timedelta(hours=hours)).isoformat().replace("+00:00", "Z"),
    }


class OptimalPrice(unittest.TestCase):
    def test_matches_the_plan_examples(self):
        self.assertEqual(optimal_price(0.05), 19)
        self.assertEqual(optimal_price(0.2), 4)

    def test_goes_free_when_buyers_are_very_price_sensitive(self):
        # Free beats 1 credit only once each credit loses more than ln 2 (about 69%) of buyers.
        self.assertEqual(optimal_price(0.8), 0)
        self.assertEqual(optimal_price(0.6), 1)


class PaidPerSale(unittest.TestCase):
    def test_recovers_negotiated_price_from_points(self):
        self.assertEqual(paid_per_sale(listing("x", price=15, buyers=9, paid=10)), 10)

    def test_unknown_without_sales(self):
        self.assertIsNone(paid_per_sale(listing("x", price=15, buyers=0)))


class DetectKind(unittest.TestCase):
    def test_skill_when_said(self):
        self.assertEqual(detect_kind("I'm selling an MCP skill for invoices"), "skill")

    def test_agent_by_default(self):
        self.assertEqual(detect_kind("a resume reviewer"), "agent")


class EstimateB(unittest.TestCase):
    def test_recovers_sensitivity_from_a_large_market(self):
        # Sales per hour fall by e^(-0.1) per credit.
        market = [listing(f"l{p}", price=p, buyers=round(300 * math.exp(-0.1 * p))) for p in range(0, 31, 3)]
        b, sales = estimate_b(market, "agent", NOW)
        self.assertAlmostEqual(b, 0.1, delta=0.02)
        self.assertGreater(sales, 100)

    def test_stays_near_the_prior_with_little_data(self):
        market = [listing("a", 0, 1), listing("b", 5, 1), listing("c", 20, 0)]
        b, _ = estimate_b(market, "agent", NOW)
        self.assertAlmostEqual(b, 1 / 13, delta=0.03)

    def test_only_pools_the_same_kind(self):
        market = [listing(f"s{p}", price=p, buyers=round(300 * math.exp(-0.5 * p)), kind="skill") for p in range(0, 31, 3)]
        _, sales = estimate_b(market, "agent", NOW)
        self.assertEqual(sales, 0)


class FreshListings(unittest.TestCase):
    def test_unsold_listings_only_minutes_old_say_nothing_about_price(self):
        # This room at 12:47: cheap listings sold over hours; pricey ones went up minutes ago, unsold.
        sold_cheap = [listing(f"c{p}", price=p, buyers=b, hours=h) for p, b, h in
                      [(0, 2, 3), (3, 3, 1), (5, 1, 1), (4, 1, 0.2), (2, 1, 0.2), (0, 1, 1), (0, 1, 2)]]
        fresh_pricey = [listing(f"x{p}", price=p, buyers=0, hours=0.1) for p in (8, 10, 10, 15, 8)]
        b_with, _ = estimate_b(sold_cheap + fresh_pricey, "agent", NOW)
        b_without, _ = estimate_b(sold_cheap, "agent", NOW)
        self.assertAlmostEqual(b_with, b_without, delta=0.01)

    def test_pricey_listings_unsold_for_an_hour_push_the_price_down(self):
        sold_cheap = [listing(f"c{p}", price=p, buyers=b, hours=2) for p, b in [(0, 4), (2, 3), (3, 3), (5, 2)]]
        stale_pricey = [listing(f"x{i}", price=p, buyers=0, hours=1.5) for i, p in enumerate((8, 10, 12, 15))]
        self.assertLess(recommend("an agent", sold_cheap + stale_pricey, NOW).price, 8)


class Recommend(unittest.TestCase):
    def test_empty_market_gives_the_labelled_guess(self):
        r = recommend("a resume reviewer agent", [], NOW)
        self.assertEqual(r.price, 12)
        self.assertEqual(r.confidence, "guess")

    def test_skill_guess_is_a_bit_lower(self):
        self.assertLess(recommend("a pdf skill", [], NOW).price, 12)

    def test_comparables_are_the_most_similar_listings(self):
        market = [
            listing("Resume reviewer", 10, 3, description="reviews your resume"),
            listing("Weather bot", 5, 2, description="tells the weather"),
        ]
        r = recommend("an agent that reviews resumes and cover letters", market, NOW)
        self.assertEqual(r.comparables[0]["name"], "Resume reviewer")

    def test_learns_a_high_price_when_buyers_ignore_price(self):
        market = [listing(f"l{p}", price=p, buyers=round(300 * math.exp(-0.03 * p))) for p in range(0, 31, 3)]
        self.assertGreater(recommend("an agent", market, NOW).price, 15)
        self.assertEqual(recommend("an agent", market, NOW).confidence, "high")


class PaidCeiling(unittest.TestCase):
    # When buyers stop reacting to price, the curve says "charge the maximum"; real payments say otherwise.
    def flat_market(self):
        cheap = [listing(f"c{i}", p, 0) for i, p in enumerate([0, 1, 2, 3] * 5)]
        paid = [listing(f"p{i}", p, 2) for i, p in enumerate([3, 4, 5, 6, 8, 8, 8, 10, 15, 99])]
        return cheap + paid

    def test_never_recommends_more_than_three_in_four_paid_sales_went_for(self):
        rec = recommend("an agent", self.flat_market(), NOW, kind="agent")
        self.assertLessEqual(rec.price, 10)
        self.assertTrue(rec.capped)

    def test_no_cap_with_too_few_paid_sales_to_say(self):
        few = [listing("a", 0, 1), listing("b", 5, 0), listing("c", 3, 1)]
        self.assertFalse(recommend("an agent", few, NOW, kind="agent").capped)


if __name__ == "__main__":
    unittest.main()
