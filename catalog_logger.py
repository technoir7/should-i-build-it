"""Poll the hackathon marketplace catalog and append each response to data/catalog.jsonl.

The analyst thread reads data/catalog.jsonl, so each line is exactly
{"ts": "<ISO time>", "catalog": <full response>}.
"""

import json
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

CATALOG_URL = "https://hackathons.crewbasecollective.com/api/marketplace/catalog?type=&search="
OUT = Path(__file__).parent / "data" / "catalog.jsonl"
INTERVAL_S = 120  # One request every 2 minutes, per PLAN.md: be polite to an undocumented API.


def fetch_catalog():
    """One HTTP GET to the marketplace."""
    req = urllib.request.Request(CATALOG_URL, headers={"User-Agent": "catalog-logger"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def main():
    OUT.parent.mkdir(exist_ok=True)
    while True:
        started = time.monotonic()
        ts = datetime.now(timezone.utc).isoformat()
        try:
            catalog = fetch_catalog()
        except Exception as e:
            # A failed poll is a gap in the record, not a reason to stop recording:
            # report it and try again next tick. Errors stay out of the jsonl so its shape holds.
            print(f"{ts} poll failed: {e!r}", file=sys.stderr, flush=True)
        else:
            with OUT.open("a") as f:
                f.write(json.dumps({"ts": ts, "catalog": catalog}) + "\n")
            print(f"{ts} ok, {len(catalog.get('listings', []))} listings", flush=True)
        time.sleep(max(0, INTERVAL_S - (time.monotonic() - started)))


if __name__ == "__main__":
    main()
