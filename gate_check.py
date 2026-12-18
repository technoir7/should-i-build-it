"""Gate: can a hosted Agentverse agent reach a URL? Deploys a throwaway probe agent and reads its logs.

Usage: .venv/bin/python gate_check.py URL [URL ...]
At 12:00 only the marketplace catalog is checked; the Gap Finder sources get checked at 1:15.
"""

import sys
import time

from agentverse import call, deploy, ensure_agent, latest_logs, load_env

PROBE_NAME = "dark-matter-gate-probe"


def probe_code(urls):
    return f'''
import requests

URLS = {urls!r}

@agent.on_event("startup")
async def probe(ctx):
    for url in URLS:
        try:
            r = requests.get(url, timeout=20, headers={{"User-Agent": "dark-matter-probe"}})
            ctx.logger.info(f"GATE {{r.status_code}} {{len(r.content)}}B {{url}}")
        except Exception as e:
            ctx.logger.info(f"GATE FAIL {{e!r}} {{url}}")
'''


def main(urls):
    load_env()
    address = ensure_agent(PROBE_NAME)
    deploy(address, {"agent.py": probe_code(urls)})
    print(f"probe {address} started; waiting for logs", flush=True)

    gate, lines = [], []
    for _ in range(20):
        time.sleep(6)
        lines = latest_logs(address)
        gate = [l for l in lines if "GATE" in l]
        if len(gate) >= len(urls):
            break
    else:
        print("timed out; raw logs:\n" + "\n".join(lines))
    print("\n".join(gate))
    call("POST", f"/agents/{address}/stop")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1:])
