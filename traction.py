"""A seller's afternoon on the Winterhack marketplace, in numbers fit for a demo slide.

Pure functions over the market history (see market.record): which seller a message names, their traction,
and the slide text. Numbers only, no model: what a builder puts in front of judges must be exactly right.
"""

import re
from collections import Counter
from datetime import datetime, timedelta, timezone

from market import median_paid, sale_events

PST = timezone(timedelta(hours=-8))  # December: no daylight saving


def _t(s):
    return datetime.fromisoformat(s)


def _clock(dt):
    return dt.astimezone(PST).strftime("%I:%M %p").lstrip("0")


def sellers(history):
    return {e["creator"] for e in history["listings"].values()}


def find_seller(history, text):
    """The seller label a message names: an exact word match, else a unique prefix of 4+ letters; None if neither."""
    words = [w.lower() for w in re.findall(r"[A-Za-z0-9_.\-]+", text)]
    labels = {s.lower(): s for s in sellers(history)}
    for w in words:
        if w in labels:
            return labels[w]
    for w in words:
        hits = [s for k, s in labels.items() if len(w) >= 4 and k.startswith(w)]
        if len(hits) == 1:
            return hits[0]
    return None


def traction(history, seller, now):
    mine = [e for e in history["listings"].values() if e["creator"] == seller]
    events = [(_t(ts), n, p) for e in mine for ts, n, p in sale_events(e)]
    points = Counter()
    for e in history["listings"].values():
        points[e["creator"]] += e["points"]
    hours = Counter()
    for ts, n, _ in events:
        hours[ts.astimezone(PST).replace(minute=0, second=0, microsecond=0)] += n
    paid = sorted(p for _, n, p in events if p > 0 for _ in range(n))
    sales = sum(e["buyers"] for e in mine)
    return {
        "seller": seller, "listings": len(mine), "sales": sales,
        "paid": len(paid), "free": sum(n for _, n, p in events if p == 0),
        "credits": sum(e["points"] - e["buyers"] for e in mine),
        "points": points[seller], "rank": 1 + sum(1 for v in points.values() if v > points[seller]),
        "sellers": len(points),
        "first_sale": min(ts for ts, _, _ in events).isoformat() if events else None,
        "best_hour": max(hours.items(), key=lambda kv: (kv[1], kv[0])) if hours else None,
        "last_hour": sum(n for ts, n, _ in events if ts > now - timedelta(hours=1)),
        "median_paid": paid[len(paid) // 2] if paid else None,
        "room_median_paid": median_paid(history),
        "best": max(mine, key=lambda e: (e["buyers"], e["points"])) if mine else None,
        "since": history["first_ts"], "until": history["last_ts"],
    }


def _first(t):
    at = _clock(_t(t["first_sale"]))
    return f"by {at}" if t["first_sale"] == _t(t["since"]).isoformat() else f"at {at}"


def _short(name, n=70):
    return name if len(name) <= n else name[:n].rsplit(" ", 1)[0] + "…"


def slide(t):
    span = f"{_clock(_t(t['since']))}–{_clock(_t(t['until']))} PST"
    if not t["sales"]:
        room = f" Paying buyers here paid a median of {t['room_median_paid']} credits." if t["room_median_paid"] else ""
        return (f"**{t['seller']}: No sales yet** across {t['listings']} listing(s) on the Winterhack marketplace "
                f"({span}).{room} Ask Winterhack Hackathon Market Intel what's selling right now.")
    hour, n = t["best_hour"]
    b = t["best"]
    lines = [
        f"**{t['seller']}: your Winterhack marketplace traction ({span})**",
        f"- **{t['sales']} sales** ({t['paid']} paid, {t['free']} free) across {t['listings']} listing(s), "
        f"**{t['credits']} credits earned**",
        f"- **Rank {t['rank']} of {t['sellers']} sellers** by points ({t['points']} pts)",
        f"- First sale {_first(t)}; best hour {_clock(hour)}–{_clock(hour + timedelta(hours=1))} "
        f"with {n} sales; {t['last_hour']} in the last hour",
        f"- Best seller: *{_short(b['name'])}* ({b['buyers']} buyers, now {b['price']} credits)",
    ]
    if t["median_paid"] is not None:
        lines.append(f"- Your paying buyers paid a median of {t['median_paid']} credits; "
                     f"across the room, {t['room_median_paid']}")
    lines += [
        "", "**Paste onto your slide:**",
        f"1. {t['sales']} sales at the Winterhack marketplace ({t['paid']} paid).",  # sales, not people: one buyer can take several
        f"2. Rank {t['rank']} of {t['sellers']} sellers by points.",
        f"3. {t['credits']} credits earned; first sale {_first(t)}.",
        "", "_Source: every listing and sale on the Winterhack marketplace, logged every 2 minutes since noon._",
    ]
    return "\n".join(lines)


HELP = (
    "I turn your afternoon on the Winterhack marketplace into a traction slide for your demo.\n\n"
    "Send your **seller name** (the name shown on your listings), e.g. *I'm cs61alab*. You get your sales "
    "(paid and free), credits earned, your rank among all sellers, your first sale and best hour, what your "
    "buyers paid against the room, and 3 lines to paste onto your slide.\n\n"
    "Built from every listing and sale on the marketplace, logged every 2 minutes since noon."
)


def reply_for(text, history, now):
    seller = find_seller(history, text)
    if seller is None:
        return HELP if len(text) < 4 or text.lower().strip(" .!?*") in ("help", "hi", "hello") else (
            "I couldn't find that seller on the Winterhack marketplace. Send the exact name shown on your "
            "listings, e.g. *I'm cs61alab*.\n\n" + HELP)
    return slide(traction(history, seller, now))
