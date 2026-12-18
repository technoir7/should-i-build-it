"""Deploy the Pricer to Agentverse as a hosted agent."""

import time
from pathlib import Path

from agentverse import call, deploy, ensure_agent, latest_logs, load_env

NAME = "Dark Matter Pricer"
HERE = Path(__file__).parent
SHORT = "Tells you what to charge for your agent or skill on the Winterhack marketplace, learned live from the room's actual sales."

if __name__ == "__main__":
    load_env()
    address = ensure_agent(NAME)
    deploy(address, {"agent.py": (HERE / "pricer_agent.py").read_text(), "pricing.py": (HERE / "pricing.py").read_text()})
    # The readme and short description are what ASI:One searches to find the agent.
    call("PUT", f"/agents/{address}", {
        "name": NAME,
        "readme": (HERE / "pricer_README.md").read_text(),
        "short_description": SHORT,
    })
    print(address, flush=True)
    time.sleep(15)
    print("\n".join(latest_logs(address)[-15:]))
