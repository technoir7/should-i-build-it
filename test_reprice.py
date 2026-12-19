import unittest
from datetime import timedelta

from reprice import FLOOR, MIN_STEP, decide, last_changes, mark_applied, recent_paid_median
from pricing import recommend
from test_pricing import NOW, listing


def ours(price, buyers=0, i="mine"):
    return {**listing("Our agent", price=price, buyers=buyers), "id": i}


# A market where 3 in 4 paid agent sales went for 8 or less, with plenty of sales: the model says 8.
MARKET = ([{**listing(f"c{i}", p, 1), "id": f"c{i}"} for i, p in enumerate([0, 1, 2, 3] * 5)]
          + [{**listing(f"p{i}", p, 3), "id": f"p{i}"} for i, p in enumerate([3, 4, 5, 6, 8, 8, 8, 10, 15, 20])])


class Decide(unittest.TestCase):
    def setUp(self):
        self.args = dict(now=NOW, pending=False, last=None)

    def test_changes_when_far_off_on_enough_data(self):
        d = decide(ours(3, buyers=1), MARKET + [ours(3, buyers=1)], **self.args)
        self.assertEqual((d["action"], d["old"]), ("change", 3))
        self.assertGreaterEqual(abs(d["new"] - 3), MIN_STEP)

    def test_holds_when_close(self):
        rec = recommend("Our agent ", MARKET, NOW, kind="agent").price
        d = decide(ours(rec - 1, buyers=1), MARKET + [ours(rec - 1, buyers=1)], **self.args)
        self.assertEqual(d["action"], "hold")
        self.assertIn("step", d["reason"])

    def test_never_while_a_buyer_is_waiting(self):
        d = decide(ours(3), MARKET + [ours(3)], NOW, pending=True, last=None)
        self.assertEqual(d["action"], "hold")
        self.assertIn("pending", d["reason"])

    def test_at_most_once_per_20_minutes(self):
        last = {"ts": (NOW - timedelta(minutes=15)).isoformat(), "sales_seen": 0}
        d = decide(ours(3), MARKET + [ours(3)], NOW, pending=False, last=last)
        self.assertEqual(d["action"], "hold")
        self.assertIn("20 min", d["reason"])

    def test_needs_new_sales_since_last_change(self):
        first = decide(ours(3), MARKET + [ours(3)], **self.args)
        last = {"ts": (NOW - timedelta(minutes=30)).isoformat(), "sales_seen": first["sales_seen"]}
        d = decide(ours(3), MARKET + [ours(3)], NOW, pending=False, last=last)
        self.assertEqual(d["action"], "hold")
        self.assertIn("no new sales", d["reason"])

    def test_never_on_low_confidence(self):
        few = [{**listing("a", 2, 1), "id": "a"}, {**listing("b", 9, 1), "id": "b"}]
        d = decide(ours(30), few + [ours(30)], **self.args)
        self.assertEqual(d["action"], "hold")
        self.assertIn("confidence", d["reason"])

    def test_every_decision_says_what_it_rests_on(self):
        d = decide(ours(3), MARKET + [ours(3)], **self.args)
        for k in ("listing_id", "old", "new", "confidence", "sales_seen", "reason"):
            self.assertIn(k, d)


class OwnRecord(unittest.TestCase):
    # The market-wide target rises as the room's prices inflate; our own listing has to earn a raise.
    def last(self, minutes, buyers):
        return {"ts": (NOW - timedelta(minutes=minutes)).isoformat(), "sales_seen": 0, "buyers": buyers}

    def test_no_raise_until_it_sells_at_the_current_price(self):
        d = decide(ours(3, buyers=2), MARKET + [ours(3, buyers=2)], NOW, pending=False, last=self.last(25, 2))
        self.assertEqual(d["action"], "hold")
        self.assertIn("no sale yet at 3", d["reason"])

    def test_raises_once_it_has_sold_at_the_current_price(self):
        d = decide(ours(3, buyers=3), MARKET + [ours(3, buyers=3)], NOW, pending=False, last=self.last(25, 2))
        self.assertEqual(d["action"], "change")
        self.assertGreater(d["new"], 3)

    def test_a_raise_is_at_most_30_percent(self):
        # One sale is a hint, not proof: step up, see if it still sells, step again.
        # The model says 8 here; from 4, one step goes to 4 + max(2, 30% of 4) = 6, not straight to 8.
        d = decide(ours(4, buyers=3), MARKET + [ours(4, buyers=3)], NOW, pending=False, last=self.last(25, 2))
        self.assertEqual((d["action"], d["new"]), ("change", 6))

    def test_drifts_down_after_30_minutes_without_a_sale(self):
        d = decide(ours(10, buyers=1), MARKET + [ours(10, buyers=1)], NOW, pending=False, last=self.last(35, 1))
        self.assertEqual((d["action"], d["new"]), ("change", 10 - MIN_STEP))
        self.assertIn("no sale in", d["reason"])

    def test_never_drifts_below_the_floor(self):
        d = decide(ours(FLOOR, buyers=0), MARKET + [ours(FLOOR, buyers=0)], NOW, pending=False, last=self.last(60, 0))
        self.assertEqual(d["action"], "hold")


class RoomTurns(unittest.TestCase):
    # The model learns from every sale since noon, so it lags when wallets run dry and the room's prices fall.
    def last(self, minutes, buyers, old, new):
        return {"ts": (NOW - timedelta(minutes=minutes)).isoformat(), "sales_seen": 0, "buyers": buyers, "old": old, "new": new}

    def test_a_raise_that_gets_no_sale_in_20_minutes_goes_back(self):
        d = decide(ours(13, buyers=3), MARKET + [ours(13, buyers=3)], NOW, pending=False, last=self.last(22, 3, 10, 13))
        self.assertEqual((d["action"], d["new"]), ("change", 10))
        self.assertIn("back to 10", d["reason"])

    def test_a_launch_price_that_never_sold_is_not_a_raise_to_undo(self):
        # Set by hand from 5 to 10 before any sale: there is no "price where it sold" to go back to.
        d = decide(ours(10, buyers=0), MARKET + [ours(10, buyers=0)], NOW, pending=False, last=self.last(27, 0, 5, 10))
        self.assertNotIn("back to", d["reason"])

    def test_a_raise_that_sold_stays(self):
        d = decide(ours(13, buyers=4), MARKET + [ours(13, buyers=4)], NOW, pending=False, last=self.last(22, 3, 10, 13))
        self.assertNotIn("back to", d["reason"])

    def test_never_raises_above_the_rooms_recent_paid_median(self):
        # Sold at 4, model says 8, a 30% step says 6, but buyers in the last hour paid a median of 5.
        d = decide(ours(4, buyers=3), MARKET + [ours(4, buyers=3)], NOW, pending=False,
                   last=self.last(25, 2, 4, 4), recent_median=5)
        self.assertEqual(d["action"], "hold")
        self.assertIn("median", d["reason"])

    def test_recent_median_counts_paid_sales_in_the_window_at_their_price(self):
        t = lambda m: (NOW - timedelta(minutes=m)).isoformat()
        history = {"listings": {
            "a": {"series": [[t(120), 0, 10], [t(90), 5, 10], [t(30), 6, 5], [t(10), 8, 5]]},  # 3 recent sales at 5
            "b": {"series": [[t(120), 0, 0], [t(20), 9, 0]]},                                   # free: ignored
            "c": {"series": [[t(120), 0, 20], [t(50), 1, 20]]}}}                                # 1 recent sale at 20
        self.assertEqual(recent_paid_median(history, NOW, timedelta(minutes=60)), 5)
        self.assertIsNone(recent_paid_median({"listings": {}}, NOW, timedelta(minutes=60)))


class Applied(unittest.TestCase):
    def test_only_the_latest_rounds_changes_for_named_listings_count(self):
        lines = [{"ts": "1", "listing_id": "a", "action": "change", "sales_seen": 5, "applied": False},
                 {"ts": "2", "listing_id": "a", "action": "change", "sales_seen": 9, "applied": False},
                 {"ts": "2", "listing_id": "b", "action": "change", "sales_seen": 9, "applied": False},
                 {"ts": "2", "listing_id": "c", "action": "hold", "sales_seen": 9, "applied": False}]
        self.assertEqual(last_changes(mark_applied(lines, {"a", "c"})), {"a": {"ts": "2", "sales_seen": 9, "buyers": None, "old": None, "new": None}})


if __name__ == "__main__":
    unittest.main()
