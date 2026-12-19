"""Reprice our own paid listings from the room's sales, with guards so prices don't flap.

`decide` is pure: one listing, the catalog, and what we know about pending requests and the last change.
The round itself (reading the catalog, checking requests, editing on the site) happens at the edge.
Usage: .venv/bin/python reprice.py [pending ids]   prints this round's decisions as JSON lines and appends them to
data/price_changes.jsonl (a "change" is logged as planned). After the site edits: reprice.py applied id1,id2
"""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from market import median_paid
from pricing import recommend

MIN_STEP = 2
MIN_GAP = timedelta(minutes=20)
# The model's target is market-wide and rises as the room's prices inflate, whatever our listing does.
# So our own record gates it: raise only after a sale at the current price; drift down when none comes.
DRIFT_AFTER = timedelta(minutes=30)
FLOOR = 3
# A raise rests on as little as one sale at the current price: step, watch, step again.
MAX_RAISE = 0.3
# The model learns from every sale since noon, so it lags when the room turns (wallets ran dry at ~4 PM and the
# median paid price fell from 10 to 5 while the model still said 23). What buyers paid lately caps any raise.
RECENT = timedelta(minutes=60)
OUR_PAID = ["f12dab21", "21e9ea5a", "186fbbfd", "6c6a2f6d", "998c2c4c"]
LOG = Path(__file__).parent / "data" / "price_changes.jsonl"


def recent_paid_median(history, now, window=RECENT):
    """Median price of paid sales in the last `window`, each at the price listed when it happened; None if none."""
    return median_paid(history, since=now - window)


def decide(mine, listings, now, pending, last, recent_median=None):
    """{"action": change|hold, "reason", listing_id, old, new, confidence, sales_seen}. `last` is the last change or None."""
    rec = recommend(f"{mine['name']} {mine.get('description', '')}", listings, now, kind=mine["type"], exclude_id=mine["id"])
    old, buyers = int(float(mine["price"])), int(mine["buyer_count"])
    d = {"listing_id": mine["id"][:8], "old": old, "new": rec.price, "confidence": rec.confidence,
         "sales_seen": rec.sales_seen, "capped": rec.capped, "buyers": buyers, "action": "hold"}
    if pending:
        return {**d, "reason": "a buy request is pending; a change would make the buyer re-confirm"}
    if last and now - datetime.fromisoformat(last["ts"]) < MIN_GAP:
        return {**d, "reason": "changed under 20 min ago; buyers may be deciding"}
    # Sales at the current price: since our last change, or ever if we never changed it. Unknown for old log lines.
    sold_here = buyers if last is None else (None if last.get("buyers") is None else buyers - last["buyers"])
    if sold_here == 0 and last:
        age = now - datetime.fromisoformat(last["ts"])
        # Only a raise earned by a sale has a price "where it sold" to return to.
        if (last.get("new") or 0) > (last.get("old") or 0) and last["new"] == old and (last.get("buyers") or 0) > 0:
            return {**d, "new": last["old"], "action": "change",
                    "reason": f"raise to {old} got no sale in {int(age.total_seconds() // 60)} min; back to {last['old']}, where it sold"}
        if age >= DRIFT_AFTER and old - MIN_STEP >= FLOOR:
            return {**d, "new": old - MIN_STEP, "action": "change",
                    "reason": f"no sale in {int(age.total_seconds() // 60)} min at {old}; lowering by {MIN_STEP}"}
    if sold_here == 0 and rec.price > old:
        return {**d, "reason": f"no sale yet at {old}; raise only after it sells at this price (model says {rec.price})"}
    if last and rec.sales_seen <= last["sales_seen"]:
        return {**d, "reason": "no new sales since the last change"}
    if rec.confidence not in ("medium", "high"):
        return {**d, "reason": f"{rec.confidence} confidence ({rec.sales_seen} sales)"}
    if abs(rec.price - old) < MIN_STEP:
        return {**d, "reason": f"within {MIN_STEP} credits of the model's {rec.price}: under the minimum step"}
    why = "3 in 4 paid sales here went for this or less" if rec.capped else "demand curve optimum"
    new = min(rec.price, old + max(MIN_STEP, round(old * MAX_RAISE))) if rec.price > old else rec.price
    step = "" if new == rec.price else f"; stepping up {int(MAX_RAISE * 100)}% at most"
    if new > old and recent_median is not None and new > recent_median:
        if recent_median - old < MIN_STEP:
            return {**d, "reason": f"model says {rec.price}, but paid sales in the last hour had a median of {recent_median}"}
        new, step = recent_median, f"; capped at the last hour's paid median, {recent_median}"
    return {**d, "new": new, "action": "change", "reason": f"model says {rec.price} ({why}), {rec.sales_seen} sales{step}"}


def last_changes(lines):
    """Per listing id prefix, the most recent applied change."""
    out = {}
    for d in lines:
        if d.get("action") == "change" and d.get("applied"):
            out[d["listing_id"]] = {"ts": d["ts"], "sales_seen": d["sales_seen"], "buyers": d.get("buyers"),
                                    "old": d.get("old"), "new": d.get("new")}
    return out


def mark_applied(lines, ids):
    """After the site edits succeed: flag this round's planned changes for these listings as applied."""
    latest = max(d["ts"] for d in lines)
    return [{**d, "applied": True} if d["ts"] == latest and d["listing_id"] in ids and d["action"] == "change" else d
            for d in lines]


if __name__ == "__main__":
    import sys
    import urllib.request

    if len(sys.argv) > 2 and sys.argv[1] == "applied":
        lines = [json.loads(x) for x in LOG.read_text().splitlines()]
        LOG.write_text("".join(json.dumps(d) + "\n" for d in mark_applied(lines, set(sys.argv[2].split(",")))))
        sys.exit(0)
    pending = set(sys.argv[1].split(",")) if len(sys.argv) > 1 and sys.argv[1] else set()
    req = urllib.request.Request("https://hackathons.crewbasecollective.com/api/marketplace/catalog?type=&search=",
                                 headers={"User-Agent": "dark-matter-reprice"})
    listings = json.load(urllib.request.urlopen(req, timeout=20))["listings"]
    for l in listings:
        l["price"], l["buyer_count"], l["points"] = int(float(l["price"])), int(l["buyer_count"]), int(l["points"])
    now = datetime.now(timezone.utc)
    history = [json.loads(x) for x in LOG.read_text().splitlines()] if LOG.exists() else []
    last = last_changes(history)
    from market import record
    room = {}
    for x in (Path(__file__).parent / "data" / "catalog.jsonl").read_text().splitlines():
        snap = json.loads(x)
        record(room, snap["catalog"]["listings"], snap["ts"])
    median = recent_paid_median(room, now)
    with LOG.open("a") as f:
        for prefix in OUR_PAID:
            mine = next(l for l in listings if l["id"].startswith(prefix))
            d = {"ts": now.isoformat(), "name": mine["name"][:60],
                 **decide(mine, listings, now, prefix in pending, last.get(prefix), median), "applied": False}
            f.write(json.dumps(d) + "\n")
            print(json.dumps(d))
