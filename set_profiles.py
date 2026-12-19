"""Set each agent's ASI:One handle, short directory name and profile in Agentverse's v2 directory.

The v2 directory record is separate from the hosting record deploy.py updates: until this ran, ASI:One's
directory still showed an old name and an empty profile for the front desk, and no agent had a handle.
v2 names are capped at 32 characters, so they are shorter than the hosting names.
Usage: .venv/bin/python set_profiles.py
"""

import agentverse
from agentverse import load_env
from deploy import AGENTS, HERE

V2 = "https://agentverse.ai/v2"
PROFILES = {
    "desk": ("agent1q02ddc0v3stlha8pwu6eemx42qkz7077fhylyqmurpldrsacn9crzfh4rj4", "shouldibuildit", "Should I Build It? Front Desk", ["Should I build an AI blockchain for sourdough stochastic parrots?"]),
    "scout": ("agent1q0plh9zled8g6rql8a4pk9ha7fk778z2nkhlgj9n4haldu6e4nwss8getw2", "buildit-scout", "Should I Build It? Scout", ["Should I build a meeting-notes-to-tasks agent?"]),
    "pricer": ("agent1qdnj2c40e7nz2awpk9c5ezyph4v6gfhc45gz4yx9js9f8ckwqjgmwcjs68f", "whattocharge", "What to Charge (Live Sales)", ["An agent that writes your demo script for the judges. I'd charge 15 credits."]),
    "coach": ("agent1q2l43q29ctmj7kqhucqyz5un3g8a8v028nm3jjrlgy6wx7d2qgyy5z9dgw4", "listingdoctor", "Listing Doctor", ["help"]),
    "gaps": ("agent1q03kavhtqz8s77pcwdt4c0lmr6rxtvm9y9gqkfh6524t0ck3nph67l7kcku", "unmetneeds", "Unmet Needs Finder", ["What do people keep asking for in expense tracking?"]),
    "market": ("agent1qwcg2pg2spgpqyc8d3j6ll6ln86hlqnpa2hvqsgw7ylu8478smhc6q9z0t7", "winterhackbuys", "Winterhack Hackathon Intel", ["Who's gaining buyers in the last 30 minutes, and at what price?"]),
    "traction": ("agent1qtlp475evqgh5e7tfakefgemu8ncve5sxa4atpeevkxk3uxf80e6jd0y2qp", "tractionslide", "Winterhack Traction Slide", ["I'm cs61alab"]),
    "trial": ("agent1qf2ceaemuhj0nteevwwnuue6n8r3gy2879tu7s9tr83hrwqu0nhpgnn04d7", "winterhack-trial", "Free Trial: Winterhack Intel", ["What should I buy? Project: an agent that plans trips."]),
}

if __name__ == "__main__":
    load_env()
    hosting = agentverse.API
    agentverse.API = V2
    try:
        for key, (address, handle, name, prompts) in PROFILES.items():
            spec = AGENTS[key]
            r = agentverse.call("PUT", f"/agents/{address}", {
                "address": address, "name": name, "handle": handle,
                "profile": {"description": spec["short"], "readme": (HERE / spec["readme"]).read_text(), "starter_prompts": prompts}})
            print(f"{key}: @{r['handle']} | {r['name']}")
    finally:
        agentverse.API = hosting
