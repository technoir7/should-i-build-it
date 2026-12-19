import unittest
from datetime import datetime, timedelta, timezone

from traction import HELP, find_seller, reply_for, slide, traction

NOON = datetime(2026, 12, 18, 20, 0, tzinfo=timezone.utc)  # 12:00 PM PST
NOW = NOON + timedelta(hours=4, minutes=15)


def t(minutes):
    return (NOON + timedelta(minutes=minutes)).isoformat()


def entry(creator, name, price, series, points):
    return {"creator": creator, "name": name, "price": price, "type": "agent", "series": series,
            "buyers": series[-1][1], "points": points}


# alice: one paid listing (2 sales at 10, then 1 at 8) and one free listing (3 takes). bob and carol outscore her.
HISTORY = {"first_ts": t(0), "last_ts": t(255), "listings": {
    "a1": entry("alice", "Alice Pricer", 8, [[t(0), 0, 10], [t(70), 2, 10], [t(190), 2, 8], [t(200), 3, 8]], 31),
    "a2": entry("alice", "Alice Free Helper", 0, [[t(0), 0, 0], [t(30), 1, 0], [t(200), 3, 0]], 3),
    "b1": entry("bob", "Bob Deck", 20, [[t(0), 0, 20], [t(100), 5, 20]], 105),
    "c1": entry("carol", "Carol Coach", 10, [[t(0), 0, 10], [t(150), 4, 10]], 44),
    "d1": entry("dave", "Dave Nothing", 5, [[t(0), 0, 5]], 0),
}}


class FindSeller(unittest.TestCase):
    def test_exact_name_anywhere_in_the_message_any_case(self):
        self.assertEqual(find_seller(HISTORY, "I'm @Alice, make my slide"), "alice")

    def test_unique_prefix_of_four_letters_or_more(self):
        self.assertEqual(find_seller(HISTORY, "caro"), "carol")

    def test_none_when_no_seller_matches(self):
        self.assertIsNone(find_seller(HISTORY, "make me a slide"))


class Traction(unittest.TestCase):
    def setUp(self):
        self.t = traction(HISTORY, "alice", NOW)

    def test_counts_paid_and_free_sales_and_credits(self):
        self.assertEqual((self.t["sales"], self.t["paid"], self.t["free"]), (6, 3, 3))
        self.assertEqual(self.t["credits"], (31 - 3) + (3 - 3))  # points are buyers + credits

    def test_rank_by_points_among_sellers_with_listings(self):
        self.assertEqual((self.t["rank"], self.t["sellers"], self.t["points"]), (3, 4, 34))

    def test_first_sale_best_hour_and_last_hour(self):
        self.assertEqual(self.t["first_sale"], t(30))
        self.assertEqual(self.t["best_hour"], (NOON + timedelta(hours=3), 3))  # 3-4 PM: 1 paid + 2 free
        self.assertEqual(self.t["last_hour"], 3)  # the 3:20 PM sales

    def test_median_paid_price_against_the_room(self):
        self.assertEqual(self.t["median_paid"], 10)  # alice's paid sales: 10, 10, 8
        self.assertEqual(self.t["room_median_paid"], 10)  # 8, 10x6, 20x5: the middle of 12 paid sales is 10

    def test_best_listing_by_buyers(self):
        self.assertEqual(self.t["best"]["name"], "Alice Pricer")


class Slide(unittest.TestCase):
    def test_states_the_numbers_in_plain_lines_with_times_in_pst(self):
        s = slide(traction(HISTORY, "alice", NOW))
        self.assertIn("1. 6 sales at the Winterhack marketplace (3 paid).", s)
        self.assertNotIn("builders", s)  # the catalog counts sales, not distinct buyers
        for bit in ("6 sales", "3 paid", "Rank 3 of 4", "12:30 PM", "3:00", "Alice Pricer", "28 credits"):
            self.assertIn(bit, s)

    def test_no_sales_is_said_plainly(self):
        s = slide(traction(HISTORY, "dave", NOW))
        self.assertIn("No sales yet", s)
        self.assertNotIn("Rank", s.split("\n")[0])


class Reply(unittest.TestCase):
    def test_help_on_greeting_and_a_slide_for_a_seller(self):
        self.assertEqual(reply_for("hi", HISTORY, NOW), HELP)
        self.assertIn("Rank 3 of 4", reply_for("I'm alice", HISTORY, NOW))

    def test_unknown_seller_says_so(self):
        self.assertIn("couldn't find", reply_for("I'm zed the builder", HISTORY, NOW))


if __name__ == "__main__":
    unittest.main()
