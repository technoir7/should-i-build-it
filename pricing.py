"""Pricer core: what should a marketplace listing charge? Pure functions, no I/O.

Demand model: a listing's sales per hour fall by a factor e^(-b) per extra credit.
Points per hour = buyers * (1 + credits), which peaks at p = 1/b - 1.
b is learned across listings of the same kind, shrunk toward a prior until
enough sales exist to trust it.
"""

import math
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone

# Sales could not happen before the marketplace opened, even for listings made earlier.
MARKET_OPEN = datetime(2026, 12, 18, 20, 0, tzinfo=timezone.utc)  # 12:00 PM PST
# Starting guesses from the organisers' sample prices (PLAN.md): 10-15 for an agent, a bit less for a skill.
PRIOR_PRICE = {"agent": 12, "skill": 9}
# How many sales the prior is worth: until the room has made about this many, the guess dominates.
PRIOR_WEIGHT_SALES = 20
# Every builder starts with 100 credits and needs 2+ purchases, so prices above this price out the room.
MAX_PRICE = 50

STOPWORDS = {
    "the", "and", "that", "for", "your", "with", "you", "this", "from", "are", "can", "what",
    "agent", "skill", "should", "charge", "price", "selling", "sell", "credits", "credit", "how", "much",
}


@dataclass
class Recommendation:
    price: int
    kind: str
    b: float
    sales_seen: int
    confidence: str
    comparables: list = field(default_factory=list)
    capped: bool = False  # True when the price was held down to what buyers here actually pay


def optimal_price(b):
    """Credits that maximise points per hour when each credit loses a fraction b of buyers."""
    best = max(0.0, 1 / b - 1)
    # Prices are whole credits: take whichever neighbour of the continuous optimum earns more.
    points = lambda p: (1 + p) * math.exp(-b * p)
    return min(MAX_PRICE, max(math.floor(best), math.ceil(best), key=points))


def paid_per_sale(listing):
    """Average credits actually paid per sale, after haggling: points = buyers + credits paid."""
    buyers = listing["buyer_count"]
    if not buyers:
        return None
    return (listing["points"] - buyers) / buyers


def detect_kind(text):
    return "skill" if re.search(r"\b(skill|mcp)\b", text, re.I) else "agent"


def _hours_on_sale(listing, now):
    created = datetime.fromisoformat(listing["created_at"].replace("Z", "+00:00"))
    return max(0.01, (now - max(created, MARKET_OPEN)).total_seconds() / 3600)


def _effective_price(listing):
    paid = paid_per_sale(listing)
    return listing["price"] if paid is None else paid


def _poisson_slope(xs, ys, hs):
    """Max-likelihood slope of log(sales rate) on price, for sales counts ys over hs hours (Newton's method).

    Poisson rather than least squares on log rates: it takes zero-sale listings at face value and gives
    a listing only minutes old almost no weight, with no smoothing constant to bias the answer.
    """
    a, slope = math.log(max(sum(ys), 0.5) / sum(hs)), 0.0
    for _ in range(50):
        mus = [h * math.exp(a + slope * x) for x, h in zip(xs, hs)]
        ga = sum(y - m for y, m in zip(ys, mus))
        gs = sum(x * (y - m) for x, y, m in zip(xs, ys, mus))
        A = sum(mus)
        B = sum(m * x for m, x in zip(mus, xs))
        C = sum(m * x * x for m, x in zip(mus, xs))
        det = A * C - B * B
        if det <= 1e-12:
            return None
        da, ds = (C * ga - B * gs) / det, (A * gs - B * ga) / det
        a, slope = a + da, max(-2.0, min(1.0, slope + ds))
        if abs(da) < 1e-9 and abs(ds) < 1e-9:
            break
    return slope


def estimate_b(listings, kind, now):
    """Price sensitivity for one kind of listing, and how many sales it rests on."""
    prior = 1 / (PRIOR_PRICE[kind] + 1)
    pool = [l for l in listings if l["type"] == kind]
    sales = sum(l["buyer_count"] for l in pool)
    if len(pool) < 3 or sales == 0:
        return prior, sales
    xs = [_effective_price(l) for l in pool]
    if len(set(xs)) < 2:
        return prior, sales
    slope = _poisson_slope(xs, [l["buyer_count"] for l in pool], [_hours_on_sale(l, now) for l in pool])
    if slope is None:
        return prior, sales
    fitted = min(1.0, max(0.005, -slope))
    return (PRIOR_WEIGHT_SALES * prior + sales * fitted) / (PRIOR_WEIGHT_SALES + sales), sales


def _words(text):
    words = (w.rstrip("s") for w in re.findall(r"[a-z]{3,}", text.lower()))
    return {w for w in words if w not in STOPWORDS}


def _similar(query, listings, kind, k=5):
    q = _words(query)

    def score(l):
        w = _words(l["name"] + " " + l.get("description", ""))
        return len(q & w) / len(q | w) if q | w else 0

    ranked = sorted(listings, key=lambda l: (score(l), l["type"] == kind, l["buyer_count"]), reverse=True)
    matches = [l for l in ranked if score(l) > 0]
    return (matches or [l for l in ranked if l["type"] == kind])[:k]


def _confidence(sales):
    # At 13 real sales the fit still leaned on the starting guess (it said 9 while nothing at 6+ had
    # sold), so "medium" waits for enough sales to outweigh the prior.
    if sales == 0:
        return "guess"
    return "low" if sales < 30 else "medium" if sales < 100 else "high"


# Below this many paid sales, what buyers pay says too little to override the curve.
CEILING_MIN_PAID_SALES = 10


def paid_ceiling(listings, kind):
    """The price 3 in 4 paid sales of this kind went for at or under, or None if too few to say.

    At 2:30 PM buyers had stopped reacting to price (flat curve), so the curve's optimum ran to MAX_PRICE.
    A buyer with 100 credits and 3 buys to make won't pay that; what they actually paid is the honest limit.
    """
    paid = sorted(p for l in listings if l["type"] == kind and l["buyer_count"]
                  for p in [paid_per_sale(l)] * l["buyer_count"] if p and p > 0)
    if len(paid) < CEILING_MIN_PAID_SALES:
        return None
    return math.floor(paid[int(0.75 * (len(paid) - 1))])


def recommend(query, listings, now, kind=None, exclude_id=None):
    """exclude_id keeps a listing out of its own comparables (it still counts toward the market fit)."""
    kind = kind or detect_kind(query)
    b, sales = estimate_b(listings, kind, now)
    price = PRIOR_PRICE[kind] if sales == 0 else optimal_price(b)
    ceiling = paid_ceiling(listings, kind)
    capped = ceiling is not None and price > ceiling
    return Recommendation(
        price=ceiling if capped else price,
        capped=capped,
        kind=kind,
        b=b,
        sales_seen=sales,
        confidence=_confidence(sales),
        comparables=_similar(query, [l for l in listings if l.get("id") != exclude_id or exclude_id is None], kind),
    )
