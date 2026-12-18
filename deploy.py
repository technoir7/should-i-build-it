"""Deploy one of our hosted agents to Agentverse, with the readme ASI:One searches.

Usage: .venv/bin/python deploy.py pricer|coach
"""

import sys
import time
from pathlib import Path

from agentverse import call, deploy, ensure_agent, latest_logs, load_env

HERE = Path(__file__).parent

AGENTS = {
    "pricer": {
        "name": "Dark Matter Pricer",
        "main": "pricer_agent.py",
        "modules": ["pricing.py"],
        "readme": "pricer_README.md",
        "short": "Tells you what to charge for your agent or skill on the Winterhack marketplace, learned live from the room's actual sales.",
    },
    "coach": {
        "name": "Dark Matter Pricing Coach",
        "main": "coach_agent.py",
        "modules": ["pricing.py", "coaching.py"],
        "readme": "coach_README.md",
        "short": "Watches your Winterhack marketplace listing and tells you when to reprice, and to what, from the room's live sales.",
    },
}

if __name__ == "__main__":
    spec = AGENTS[sys.argv[1]]
    load_env()
    address = ensure_agent(spec["name"])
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
