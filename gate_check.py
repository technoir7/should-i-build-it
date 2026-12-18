"""Gate: can a hosted Agentverse agent reach a URL? Deploys a throwaway probe agent and reads its logs.

Usage: .venv/bin/python gate_check.py URL [URL ...]
At 12:00 only the marketplace catalog is checked; the Gap Finder sources get checked at 1:15.
"""

import json
import os
import sys
import time
import urllib.request
from pathlib import Path

API = "https://agentverse.ai/v1/hosting"
PROBE_NAME = "dark-matter-gate-probe"


def load_env(path=Path(__file__).parent / ".env"):
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def call(method, path, body=None):
    """One round trip to the Agentverse hosting API."""
    req = urllib.request.Request(
        API + path,
        method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={
            "Authorization": f"Bearer {os.environ['AGENTVERSE_KEY']}",
            "Content-Type": "application/json",
            "User-Agent": "dark-matter-gate",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read()
            return json.loads(raw) if raw else None
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{method} {path} -> {e.code}: {e.read()[:500]!r}") from e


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
    agents = call("GET", "/agents")
    agents = agents.get("items", agents) if isinstance(agents, dict) else agents
    existing = next((a for a in agents if a["name"] == PROBE_NAME), None)
    address = existing["address"] if existing else call("POST", "/agents", {"name": PROBE_NAME})["address"]
    if existing and existing.get("running"):
        call("POST", f"/agents/{address}/stop")
    code = json.dumps([{"language": "python", "name": "agent.py", "value": probe_code(urls)}])
    call("PUT", f"/agents/{address}/code", {"code": code})
    call("POST", f"/agents/{address}/start")
    print(f"probe {address} started; waiting for logs", flush=True)

    want = len(urls)
    for _ in range(20):
        time.sleep(6)
        logs = call("GET", f"/agents/{address}/logs/latest") or []
        lines = [l.get("log_entry", str(l)) for l in logs]
        gate = [l for l in lines if "GATE" in l]
        if len(gate) >= want:
            break
    else:
        print("timed out; raw logs:\n" + "\n".join(lines))
    print("\n".join(gate))
    call("POST", f"/agents/{address}/stop")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1:])
