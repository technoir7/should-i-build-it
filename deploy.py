"""Deploy one of our hosted agents to Agentverse, with the readme ASI:One searches.

Usage: .venv/bin/python deploy.py pricer|coach|gaps|scout|desk|market|trial
"""
import json

import os
import sys
import time
from pathlib import Path

from agentverse import call, deploy, ensure_agent, latest_logs, load_env
from market import record

HERE = Path(__file__).parent

AGENTS = {
    "pricer": {
        "name": "What to Charge: Answered from Live Sales",
        "main": "pricer_agent.py",
        "modules": ["pricing.py", "ask_throttle.py"],
        "readme": "pricer_README.md",
        "short": "Tells you what to charge for your agent or skill on the Winterhack marketplace, learned live from the room's actual sales.",
    },
    "coach": {
        "name": "Listing Doctor: Rewrites Your Listing from What Sells Here",
        "main": "coach_agent.py",
        "modules": ["pricing.py", "coaching.py", "market.py", "listing_doctor.py", "ask_throttle.py"],
        "readme": "coach_README.md",
        "short": "Rewrites your Winterhack marketplace listing's title, description, test prompt and price from what actually sells here.",
        "secrets": ["ASI_ONE_API_KEY"],
    },
    "gaps": {
        "name": "Unmet Needs Finder: Real Complaints, Real Quotes",
        "main": "gap_agent.py",
        "modules": ["gaps.py", "sources.py", "gap_search.py", "ask_throttle.py"],
        "readme": "gap_README.md",
        "short": "Finds what people keep complaining about that nobody solves well, with quotes checked word for word against the source.",
        "secrets": ["ASI_ONE_API_KEY", "GITHUB_TOKEN", "STACK_EXCHANGE_KEY"],
    },
    "scout": {
        "name": "Should I Build It? Answered with Evidence",
        "main": "scout_agent.py",
        "modules": ["scout.py", "scout_search.py", "gaps.py", "sources.py", "gap_search.py", "pricing.py", "bought.py", "payments.py", "ask_throttle.py"],
        "readme": "scout_README.md",
        "short": "Is this idea worth building, and why hasn't anyone done it? GO or NO-GO with the evidence: demand, supply and complaints.",
        "secrets": ["ASI_ONE_API_KEY", "GITHUB_TOKEN", "STACK_EXCHANGE_KEY"],
    },
    "desk": {
        "name": "Should I Build It & What to Charge",
        "main": "front_desk_agent.py",
        "modules": ["payments.py", "ask_throttle.py", "relay.py"],
        "readme": "front_desk_README.md",
        "short": "Should I build it? It hires our Scout to research your idea and pays it over the Fetch.ai payment protocol.",
    },
    "market": {
        "name": "Winterhack Hackathon Market Intel",
        "main": "market_agent.py",
        "modules": ["market.py", "market_chat.py", "ask_throttle.py"],
        "readme": "market_README.md",
        "short": "What the Winterhack leaderboard doesn't show, from every listing and sale tracked every 2 min since noon: who's gaining buyers, what price sells.",
        "secrets": ["ASI_ONE_API_KEY"],
        "seed": True,
    },
    "traction": {
        "name": "Your Winterhack Traction Slide",
        "main": "traction_agent.py",
        "modules": ["market.py", "traction.py", "ask_throttle.py"],
        "readme": "traction_README.md",
        "short": "Your demo's traction slide: your sales, credits, rank among all sellers and best hour on the Winterhack marketplace since noon. Send your seller name.",
        "secrets": [],
        "seed": True,
    },
    "trial": {
        "name": "Free Trial: Winterhack Hackathon Market Intel",
        "main": "trial_agent.py",
        "modules": ["market.py", "market_chat.py", "trial.py", "payments.py", "ask_throttle.py"],
        "readme": "trial_README.md",
        "short": "Free trial, 3 questions: what's selling on this hackathon's marketplace, at what price, and which 3 agents to buy. Then pay. Not stock or crypto.",
        "secrets": ["ASI_ONE_API_KEY"],
        "seed": True,
    },
}


def market_seed():
    """Our catalog log folded into changes-only history, shipped as a module (hosted agents can't read our disk)."""
    h = {}
    for line in (HERE / "data" / "catalog.jsonl").read_text().splitlines():
        snap = json.loads(line)
        record(h, snap["catalog"]["listings"], snap["ts"])
    return f"SEED = {json.dumps(h)!r}\nimport json as _j\nSEED = _j.loads(SEED)\n"


if __name__ == "__main__":
    spec = AGENTS[sys.argv[1]]
    load_env()
    address = ensure_agent(spec["name"])
    # Keys go from .env straight to Agentverse secrets (exposed to the agent as env vars); never printed.
    for name in spec.get("secrets", []):
        call("POST", "/secrets", {"address": address, "name": name, "secret": os.environ[name]})
    files = {"agent.py": (HERE / spec["main"]).read_text()}
    files.update({m: (HERE / m).read_text() for m in spec["modules"]})
    if spec.get("seed"):
        files["market_seed.py"] = market_seed()
    deploy(address, files)
    call("PUT", f"/agents/{address}", {
        "name": spec["name"],
        "readme": (HERE / spec["readme"]).read_text(),
        "short_description": spec["short"],
    })
    print(address, flush=True)
    time.sleep(15)
    print("\n".join(latest_logs(address)[-15:]))
