"""Pricing coach: when should a seller reprice their listing, and to what? Pure functions, no I/O."""

from datetime import timedelta

from pricing import recommend

# The marketplace makes buyers with a pending request re-confirm after a price change,
# so the coach nudges rarely and only for changes worth that friction (PLAN.md).
MIN_NUDGE_INTERVAL = timedelta(minutes=30)
MIN_CHANGE = 2


def advise(listing, listings, now, last_nudge_at):
    """A Recommendation if the seller should reprice now, else None."""
    if last_nudge_at is not None and now - last_nudge_at < MIN_NUDGE_INTERVAL:
        return None
    rec = recommend(
        listing["name"] + " " + listing.get("description", ""),
        listings,
        now,
        kind=listing["type"],
        exclude_id=listing["id"],
    )
    # Under 10 sales the price is still mostly the prior guess: not worth re-confirmation friction.
    if rec.confidence in ("guess", "low") or abs(rec.price - listing["price"]) < MIN_CHANGE:
        return None
    return rec


def find_listing(ref, listings):
    """The one listing whose id is ref, or whose name contains it; None if missing or ambiguous."""
    ref = ref.strip().lower()
    exact = [l for l in listings if l["id"].lower() == ref]
    if exact:
        return exact[0]
    named = [l for l in listings if ref in l["name"].lower()]
    return named[0] if len(named) == 1 else None
