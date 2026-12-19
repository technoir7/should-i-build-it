"""Export what only Agentverse holds, for the case study: each hosted agent's storage (state, receipts,
message history) and latest logs, every on-chain tx hash we can find, and our listings' final counts.

Usage: .venv/bin/python export_agentverse.py OUT_DIR
Fails, leaving the files for inspection, if any secret from .env appears in what it wrote.
"""
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from agentverse import call, latest_logs, load_env
from set_profiles import PROFILES

CATALOG = "https://hackathons.crewbasecollective.com/api/marketplace/catalog?type=&search="
US = "cs61alab"
SECRETS = ["AGENTVERSE_KEY", "ASI_ONE_API_KEY", "GITHUB_TOKEN", "STACK_EXCHANGE_KEY"]
TX = re.compile(r"\b[0-9A-F]{64}\b")


def storage(address):
    """Every stored key and value: one request per page of the store."""
    items, cursor = [], None
    while True:
        r = call("GET", f"/agents/{address}/storage" + (f"?cursor={urllib.parse.quote(cursor)}" if cursor else ""))
        items += r["items"]
        cursor = r.get("next_cursor")
        if not cursor or not r["items"]:
            return items


def main(out):
    load_env()
    out.mkdir(parents=True, exist_ok=True)
    txs = {}
    for key, (address, handle, v2name, _) in PROFILES.items():
        d = out / key
        d.mkdir(exist_ok=True)
        meta = call("GET", f"/agents/{address}")
        (d / "agent.json").write_text(json.dumps(
            {k: meta.get(k) for k in ("name", "address", "running", "compiled", "revision")} | {"handle": handle, "v2_name": v2name},
            indent=2))
        items = storage(address)
        (d / "storage.json").write_text(json.dumps(items, indent=1))
        logs = latest_logs(address)
        (d / "logs_latest.txt").write_text("\n".join(logs))
        for text in [i["value"] for i in items] + logs:
            for tx in TX.findall(str(text)):
                txs.setdefault(tx, set()).add(key)
        print(f"{key}: {len(items)} stored keys, {len(logs)} log lines")
    (out / "tx_hashes.json").write_text(json.dumps(
        [{"tx": t, "seen_in": sorted(k), "explorer": f"https://explore-dorado.fetch.ai/transactions/{t}"}
         for t, k in sorted(txs.items())], indent=2))
    req = urllib.request.Request(CATALOG, headers={"User-Agent": "dark-matter-export"})
    listings = json.load(urllib.request.urlopen(req, timeout=20))["listings"]
    ours = [{k: l.get(k) for k in ("id", "name", "type", "price", "buyer_count", "points", "created_at")}
            for l in listings if l["creator_label"] == US]
    (out / "our_listings_final.json").write_text(json.dumps(
        {"taken_at": datetime.now(timezone.utc).isoformat(), "listings": ours}, indent=2))
    leaked = [p.name for p in out.rglob("*") if p.is_file()
              for s in SECRETS if os.environ.get(s) and os.environ[s] in p.read_text(errors="ignore")]
    if leaked:
        raise SystemExit(f"a secret value appears in {sorted(set(leaked))}: not done")
    print(f"{len(txs)} tx hashes, {len(ours)} listings; no secrets found in the export")


if __name__ == "__main__":
    main(Path(sys.argv[1]).expanduser())
