"""Deploy the Pricer to Agentverse as a hosted agent."""

import time
from pathlib import Path

from agentverse import deploy, ensure_agent, latest_logs, load_env

NAME = "Dark Matter Pricer"
HERE = Path(__file__).parent

if __name__ == "__main__":
    load_env()
    address = ensure_agent(NAME)
    deploy(address, {"agent.py": (HERE / "pricer_agent.py").read_text(), "pricing.py": (HERE / "pricing.py").read_text()})
    print(address, flush=True)
    time.sleep(15)
    print("\n".join(latest_logs(address)[-15:]))
