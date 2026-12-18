import math
import unittest
from datetime import timedelta

from coaching import advise, find_listing
from test_pricing import NOW, listing


def with_id(l, i):
    return {**l, "id": i}


# Buyers here barely care about price: the market optimum is far above 5.
PRICE_BLIND = [with_id(listing(f"l{p}", price=p, buyers=round(300 * math.exp(-0.03 * p))), f"m{p}") for p in range(0, 31, 3)]


class Advise(unittest.TestCase):
    def test_nudges_up_when_market_pays_more(self):
        mine = with_id(listing("Meeting notes to tasks", price=5, buyers=2), "mine")
        rec = advise(mine, PRICE_BLIND + [mine], NOW, last_nudge_at=None)
        self.assertIsNotNone(rec)
        self.assertGreater(rec.price, 5)

    def test_silent_when_already_close(self):
        # The curve's optimum here is about 32, but 3 in 4 paid sales went for 24 or less, so 24 is the most to ask.
        p = 24
        close = with_id(listing("Meeting notes to tasks", price=p, buyers=round(300 * math.exp(-0.03 * p))), "mine")
        self.assertIsNone(advise(close, PRICE_BLIND + [close], NOW, last_nudge_at=None))

    def test_at_most_one_nudge_per_half_hour(self):
        mine = with_id(listing("Meeting notes to tasks", price=5, buyers=2), "mine")
        self.assertIsNone(advise(mine, PRICE_BLIND + [mine], NOW, last_nudge_at=NOW - timedelta(minutes=20)))
        self.assertIsNotNone(advise(mine, PRICE_BLIND + [mine], NOW, last_nudge_at=NOW - timedelta(minutes=40)))

    def test_never_nudges_on_a_guess(self):
        mine = with_id(listing("Meeting notes to tasks", price=40, buyers=0), "mine")
        self.assertIsNone(advise(mine, [mine], NOW, last_nudge_at=None))

    def test_never_nudges_on_a_handful_of_sales(self):
        few = [with_id(listing(f"f{p}", price=p, buyers=1), f"f{p}") for p in (0, 5, 10)]
        mine = with_id(listing("Meeting notes to tasks", price=40, buyers=0), "mine")
        self.assertIsNone(advise(mine, few + [mine], NOW, last_nudge_at=None))

    def test_does_not_compare_a_listing_with_itself(self):
        mine = with_id(listing("Meeting notes to tasks", price=5, buyers=2), "mine")
        rec = advise(mine, PRICE_BLIND + [mine], NOW, last_nudge_at=None)
        self.assertNotIn("mine", [c["id"] for c in rec.comparables])

    def test_uses_the_listings_own_kind(self):
        skills = [with_id({**l, "type": "skill"}, l["id"]) for l in PRICE_BLIND]
        mine = with_id(listing("Meeting notes to tasks", price=5, buyers=2, kind="skill"), "mine")
        self.assertEqual(advise(mine, skills + [mine], NOW, last_nudge_at=None).kind, "skill")


class FindListing(unittest.TestCase):
    MARKET = [with_id(listing("Scout: 50 open jobs for your resume", 0, 1), "a"),
              with_id(listing("Shelf Elf: find an agent", 3, 0), "b")]

    def test_by_name_fragment_any_case(self):
        self.assertEqual(find_listing("shelf elf", self.MARKET)["id"], "b")

    def test_by_id(self):
        self.assertEqual(find_listing("a", self.MARKET)["id"], "a")

    def test_none_when_ambiguous_or_missing(self):
        self.assertIsNone(find_listing("e", self.MARKET))
        self.assertIsNone(find_listing("weather", self.MARKET))


if __name__ == "__main__":
    unittest.main()
