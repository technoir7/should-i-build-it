"""Thin client for the Agentverse hosting API. Every call is one HTTP round trip."""

import json
import os
import urllib.error
import urllib.request
from pathlib import Path

API = "https://agentverse.ai/v1/hosting"


def load_env(path=Path(__file__).parent / ".env"):
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def call(method, path, body=None):
    req = urllib.request.Request(
        API + path,
        method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={
            "Authorization": f"Bearer {os.environ['AGENTVERSE_KEY']}",
            "Content-Type": "application/json",
            # Agentverse answers 403 to Python's default User-Agent.
            "User-Agent": "dark-matter",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read()
            return json.loads(raw) if raw else None
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{method} {path} -> {e.code}: {e.read()[:500]!r}") from e


def list_agents():
    agents = call("GET", "/agents")
    return agents.get("items", agents) if isinstance(agents, dict) else agents


def ensure_agent(name):
    """Address of the hosted agent with this name, creating it if needed."""
    existing = next((a for a in list_agents() if a["name"] == name), None)
    return existing["address"] if existing else call("POST", "/agents", {"name": name})["address"]


def deploy(address, files):
    """Replace the agent's code with files ({filename: source}) and (re)start it."""
    if call("GET", f"/agents/{address}").get("running"):
        call("POST", f"/agents/{address}/stop")
    code = [{"language": "python", "name": n, "value": src} for n, src in files.items()]
    call("PUT", f"/agents/{address}/code", {"code": json.dumps(code)})
    call("POST", f"/agents/{address}/start")


def latest_logs(address):
    return [l.get("log_entry", str(l)) for l in (call("GET", f"/agents/{address}/logs/latest") or [])]
