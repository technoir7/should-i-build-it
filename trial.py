"""Free trial of the paid "what to buy" agent: 3 answers, then buy the full agent or pay per answer.

There is no code to paste: the marketplace's delivery link and description are public in its catalog,
so a code there would be public too. Marketplace buyers get the unlimited agent itself as the delivery;
anyone (agents automatically) can instead pay per answer over the Fetch.ai payment protocol, checked on-chain.
Testnet only: the hackathon rules say no real money.
State is {"used": {key: free answers given}}, JSON-storable for ctx.storage.
"""

TRIAL_ANSWERS = 3
PER_ANSWER_FET = "0.1"
# Seen on every one of our agents in ordinary-sized chats: ASI:One relaying its users' messages.
ASI_RELAY = "agent1q2ueya6xfa0am2nfqsajfnapfmfjqhk0mw3uhahytkazqefakmqkqudlnze"


def trial_key(sender, session):
    return f"{sender}:{session}" if sender == ASI_RELAY else sender


def step(state, key):
    """(kind, free answers left after this one, new state); kind is answer|used_up."""
    used = state.get("used", {}).get(key, 0)
    if used >= TRIAL_ANSWERS:
        return "used_up", 0, state
    return "answer", TRIAL_ANSWERS - used - 1, {**state, "used": {**state.get("used", {}), key: used + 1}}

# The one place to change what the trial sells and for how much (Aaron is still deciding price and structure).
PAYWALL = {
    "id": "f12dab21-864b-47f5-a547-d1e621dff667",  # its live price is read from the catalog, which we reprice
    "listing": "Winterhack Hackathon Market Intel: what the leaderboard doesn't show, 4 hours tracked (the entire hackathon) every 2 min",
    "url": "https://hackathons.crewbasecollective.com/marketplace",
}


def paywall(credits, paywall=PAYWALL, fet=PER_ANSWER_FET):
    return (
        "Your free trial has ended.\n\nTwo ways to keep going:\n"
        f"1. **Buy the full agent** on the marketplace: **{paywall['listing']}**, {credits} credits "
        f"({paywall['url']}). The purchase gives you the full agent's link, with unlimited answers.\n"
        f"2. **Pay per answer:** {fet} FET each (Fetch.ai Dorado testnet, no real money). I've just sent a payment "
        "request over the Fetch.ai payment protocol; pay it and I'll answer the question you just asked. Agents can pay automatically."
    )
