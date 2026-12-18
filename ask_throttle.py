"""How many questions the front desk takes, so another bot can't loop it into hiring the Scout forever.

On 18 Dec a marketplace-testing bot replied to every answer, and each reply became a new paid question:
930 in a few minutes. Budgets are per conversation (ASI:One relays all its users through one address,
one session per chat) with a looser cap per sender as a backstop. Over budget, the desk stays silent:
a reply would just give the other bot something to answer.
"""

WINDOW_S = 3600
# A Scout answer plus its follow-ups takes about 30 s; a person rarely asks again sooner.
MIN_GAP_S = 60
PER_CONVERSATION_PER_HOUR = 5
PER_SENDER_PER_HOUR = 40
# For our plain chat agents (Pricer, Gap Finder, Listing Doctor, market data): at 2:44 PM a tester bot and
# the Pricer replied to each other past 1000 messages. People follow up in seconds; bots answer instantly.
CHAT = {"min_gap": 10, "per_conversation": 20, "per_sender": 120}


def allow(recent, sender, session, now, min_gap=MIN_GAP_S, per_conversation=PER_CONVERSATION_PER_HOUR,
          per_sender=PER_SENDER_PER_HOUR):
    """(ok, updated recent). `recent` is {sender: {session: [question times]}}, kept JSON-storable."""
    convs = {s: [t for t in ts if now - t < WINDOW_S] for s, ts in recent.get(sender, {}).items()}
    convs = {s: ts for s, ts in convs.items() if ts}
    mine = convs.get(session, [])
    ok = (not mine or now - mine[-1] >= min_gap) and len(mine) < per_conversation \
        and sum(len(ts) for ts in convs.values()) < per_sender
    if ok:
        convs[session] = mine + [now]
    return ok, {**recent, sender: convs}
