"""Deploy one of our hosted agents to Agentverse, with the readme ASI:One searches.

Usage: .venv/bin/python deploy.py pricer|coach|gaps|scout|desk
"""

import os
import sys
import time
from pathlib import Path

from agentverse import call, deploy, ensure_agent, latest_logs, load_env

HERE = Path(__file__).parent

AGENTS = {
    "pricer": {
        "name": "What Should I Charge? Live-Sales Pricer | Dark Matter",
        "main": "pricer_agent.py",
        "modules": ["pricing.py"],
        "readme": "pricer_README.md",
        "short": "Tells you what to charge for your agent or skill on the Winterhack marketplace, learned live from the room's actual sales.",
    },
    "coach": {
        "name": "Price Radar: Reprice Alerts from Live Sales | Dark Matter",
        "main": "coach_agent.py",
        "modules": ["pricing.py", "coaching.py"],
        "readme": "coach_README.md",
        "short": "Price Radar: watches your Winterhack marketplace listing and tells you when to reprice, and to what, from the room's live sales.",
    },
    "gaps": {
        "name": "Unmet Needs Finder: Real Complaints | Dark Matter",
        "main": "gap_agent.py",
        "modules": ["gaps.py", "sources.py", "gap_search.py"],
        "readme": "gap_README.md",
        "short": "Finds what people keep complaining about that nobody solves well, with quotes checked word for word against the source.",
        "secrets": ["ASI_ONE_API_KEY", "GITHUB_TOKEN", "STACK_EXCHANGE_KEY"],
    },
    "scout": {
        "name": "Should I Build It? Idea Scout | Dark Matter",
        "main": "scout_agent.py",
        "modules": ["scout.py", "scout_search.py", "gaps.py", "sources.py", "gap_search.py", "pricing.py", "bought.py", "payments.py"],
        "readme": "scout_README.md",
        "short": "Is this idea worth building, and why hasn't anyone done it? GO or NO-GO with the evidence: demand, supply and complaints.",
        "secrets": ["ASI_ONE_API_KEY", "GITHUB_TOKEN", "STACK_EXCHANGE_KEY"],
    },
    "desk": {
        "name": "Should I Build It? Ask Dark Matter",
        "main": "front_desk_agent.py",
        "modules": ["payments.py"],
        "readme": "front_desk_README.md",
        "short": "Should I build it? Dark Matter hires its Scout to research your idea and pays it over the Fetch.ai payment protocol.",
    },
}

if __name__ == "__main__":
    spec = AGENTS[sys.argv[1]]
    load_env()
    address = ensure_agent(spec["name"])
    # Keys go from .env straight to Agentverse secrets (exposed to the agent as env vars); never printed.
    for name in spec.get("secrets", []):
        call("POST", "/secrets", {"address": address, "name": name, "secret": os.environ[name]})
    files = {"agent.py": (HERE / spec["main"]).read_text()}
    files.update({m: (HERE / m).read_text() for m in spec["modules"]})
    deploy(address, files)
    call("PUT", f"/agents/{address}", {
        "name": spec["name"],
        "readme": (HERE / spec["readme"]).read_text(),
        "short_description": spec["short"],
    })
    print(address, flush=True)
    time.sleep(15)
    print("\n".join(latest_logs(address)[-15:]))
