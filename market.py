"""Market history for the hackathon marketplace: every listing's buyers and price over time.

Stored as changes only (one point per listing each time its buyers or price move), so the whole
afternoon fits in agent storage. Pure: no I/O.
"""
import csv
import io
from datetime import datetime, timedelta

BANDS = [("free", 0, 0), ("1-4", 1, 4), ("5", 5, 5), ("6-9", 6, 9), ("10+", 10, 10**9)]


def _t(s):
    return datetime.fromisoformat(s)


def record(history, listings, ts):
    """Fold one catalog snapshot (taken at ISO time `ts`) into `history`."""
    known = history.setdefault("listings", {})
    history.setdefault("first_ts", ts)
    history["last_ts"] = ts
    for l in listings:
        e = known.setdefault(l["id"], {"series": []})
        e.update(name=l["name"], creator=l["creator_label"], type=l["type"], price=l["price"],
                 buyers=l["buyer_count"], points=l.get("points", 0), listed_at=l.get("created_at") or ts)
        point = [ts, l["buyer_count"], l["price"]]
        if not e["series"] or e["series"][-1][1:] != point[1:]:
            e["series"].append(point)
    return history


def _buyers_at(entry, t):
    before = [p for p in entry["series"] if _t(p[0]) <= t]
    return before[-1][1] if before else 0


def sales_between(history, t0, t1):
    """Buyers each listing gained in (t0, t1]; listings with none are left out."""
    gained = {}
    for id_, e in history["listings"].items():
        n = _buyers_at(e, t1) - _buyers_at(e, t0)
        if n > 0:
            gained[id_] = n
    return gained


def price_bands(history):
    out = []
    for band, lo, hi in BANDS:
        ls = [e for e in history["listings"].values() if lo <= e["price"] <= hi]
        buyers = sum(e["buyers"] for e in ls)
        out.append({"band": band, "listings": len(ls), "buyers": buyers,
                    "buyers_per_listing": round(buyers / len(ls), 2) if ls else None})
    return out


def _row(e):
    return {"name": e["name"], "creator": e["creator"], "type": e["type"], "price": e["price"],
            "buyers": e["buyers"], "points": e["points"]}


def summary(history, now):
    ls = history["listings"]
    recent = sales_between(history, now - timedelta(minutes=30), now)
    by_type = {}
    for e in ls.values():
        t = by_type.setdefault(e["type"], {"listings": 0, "buyers": 0})
        t["listings"] += 1
        t["buyers"] += e["buyers"]
    return {
        "data_from": history["first_ts"], "data_to": history["last_ts"],
        "listings": len(ls), "buyers": sum(e["buyers"] for e in ls.values()),
        "unsold_listings": sum(1 for e in ls.values() if e["buyers"] == 0),
        "last_30_min": {"buyers": sum(recent.values()),
                        "selling": sorted(({**_row(ls[i]), "new_buyers": n} for i, n in recent.items()),
                                          key=lambda r: -r["new_buyers"])[:8]},
        "top_by_points": sorted((_row(e) for e in ls.values()), key=lambda r: -r["points"])[:8],
        "price_bands": price_bands(history),
        "by_type": by_type,
        "newest": sorted(({**_row(e), "listed_at": e["listed_at"]} for e in ls.values()),
                         key=lambda r: r["listed_at"], reverse=True)[:5],
    }


def to_csv(history):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["name", "creator", "type", "price", "buyers", "points", "listed_at"])
    for e in sorted(history["listings"].values(), key=lambda e: -e["points"]):
        w.writerow([e["name"], e["creator"], e["type"], e["price"], e["buyers"], e["points"], e["listed_at"]])
    return buf.getvalue()
