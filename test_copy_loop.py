import unittest
from datetime import datetime, timedelta, timezone

from copy_loop import choose_next, rank_of_ours, title_versions, winning_words

T0 = datetime(2026, 12, 18, 21, 0, tzinfo=timezone.utc)


def snap(minutes, listings):
    return {"ts": (T0 + timedelta(minutes=minutes)).isoformat(), "catalog": {"listings": listings}}


def item(id_, name, buyers, creator="cs61alab"):
    return {"id": id_, "name": name, "buyer_count": buyers, "creator_label": creator}


class TitleVersions(unittest.TestCase):
    def test_splits_history_at_each_rename_and_counts_sales_under_each(self):
        snaps = [snap(0, [item("a", "Old", 0)]), snap(10, [item("a", "Old", 1)]),
                 snap(20, [item("a", "New", 1)]), snap(30, [item("a", "New", 3)])]
        v = title_versions(snaps, "a")
        self.assertEqual([(x["name"], x["sales"]) for x in v], [("Old", 1), ("New", 2)])
        self.assertEqual(v[1]["since"], T0 + timedelta(minutes=20))

    def test_skips_snapshots_where_the_listing_is_absent(self):
        snaps = [snap(0, []), snap(10, [item("a", "Only", 0)])]
        self.assertEqual([x["name"] for x in title_versions(snaps, "a")], ["Only"])


class ChooseNext(unittest.TestCase):
    def versions(self, since_min, sales):
        return [{"name": "x", "since": T0 + timedelta(minutes=since_min), "sales": sales}]

    def test_picks_the_title_live_longest_without_a_sale(self):
        now = T0 + timedelta(minutes=90)
        got = choose_next({"a": self.versions(0, 0), "b": self.versions(30, 0)}, now)
        self.assertEqual(got, "a")

    def test_never_touches_a_title_that_is_selling(self):
        now = T0 + timedelta(minutes=90)
        self.assertEqual(choose_next({"a": self.versions(0, 2), "b": self.versions(30, 0)}, now), "b")

    def test_skips_listings_in_a_manual_test(self):
        now = T0 + timedelta(minutes=90)
        got = choose_next({"a": self.versions(0, 0), "b": self.versions(30, 0)}, now, frozen={"a"})
        self.assertEqual(got, "b")

    def test_gives_a_new_title_time_to_be_seen(self):
        now = T0 + timedelta(minutes=20)
        self.assertIsNone(choose_next({"a": self.versions(0, 0)}, now))


class Search(unittest.TestCase):
    def test_positions_are_one_based_and_only_ours(self):
        listings = [item("x", "a", 0, "other"), item("y", "b", 0), item("z", "c", 0, "other"), item("w", "d", 0)]
        self.assertEqual(rank_of_ours(listings, "cs61alab"), [2, 4])


class WinningWords(unittest.TestCase):
    def test_counts_title_words_of_listings_that_just_sold_excluding_ours_and_filler(self):
        snaps = [snap(0, [item("a", "Trip planner agent", 0, "o"), item("b", "Joke bot", 0, "o"), item("c", "Our planner", 0)]),
                 snap(30, [item("a", "Trip planner agent", 2, "o"), item("b", "Joke bot", 0, "o"), item("c", "Our planner", 1)])]
        words = dict(winning_words(snaps, T0, "cs61alab"))
        self.assertEqual(words.get("planner"), 2)
        self.assertNotIn("joke", words)
        self.assertNotIn("agent", words)


if __name__ == "__main__":
    unittest.main()
