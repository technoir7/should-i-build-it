"""Copy loop: which of our listing titles is doing worst, and what words are selling for others.

Observe: the catalog log (data/catalog.jsonl) and live search results for buyer-style queries.
Decide: change one title per round, the one live longest without a sale, so each change can be
judged on its own. Act happens on the marketplace site; this script only reports.

Run: .venv/bin/python copy_loop.py
"""
import json
import re
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone

CATALOG = "https://hackathons.crewbasecollective.com/api/marketplace/catalog?type=&search="
US = "cs61alab"
# What a builder in this room might type when looking for us.
BUYER_QUERIES = ["price", "pricing", "what to charge", "should I build", "idea", "validate", "market research",
                 "demand", "competitor", "reprice", "startup", "complaints", "customer", "launch"]
# A title gets this long on the shelf before we judge it: about 10 market-wide sales at today's pace.
MIN_LIVE = timedelta(minutes=30)
# Listings in an A/B test Aaron runs by hand; the loop must not touch their titles.
FROZEN = {"f12dab21-864b-47f5-a547-d1e621dff667"}
FILLER = {"agent", "agents", "your", "with", "from", "that", "this", "the", "and", "for", "any", "free", "you", "what",
          "into", "skill", "tool", "tools", "get", "it", "a", "an", "of", "to", "in", "on", "by", "or", "is"}


def _ts(s):
    return datetime.fromisoformat(s)


def title_versions(snapshots, listing_id):
    """Each title the listing has had, when it went live, and the sales it gained while live."""
    versions = []
    for s in snapshots:
        l = next((x for x in s["catalog"]["listings"] if x["id"] == listing_id), None)
        if l is None:
            continue
        if not versions or versions[-1]["name"] != l["name"]:
            versions.append({"name": l["name"], "since": _ts(s["ts"]), "start": l["buyer_count"], "sales": 0})
        versions[-1]["sales"] = l["buyer_count"] - versions[-1]["start"]
    return versions


def choose_next(versions_by_listing, now, frozen=FROZEN):
    """The listing whose current title has been live longest (and long enough) without a sale, or None."""
    stale = [(v[-1]["since"], lid) for lid, v in versions_by_listing.items()
             if lid not in frozen and v and v[-1]["sales"] == 0 and now - v[-1]["since"] >= MIN_LIVE]
    return min(stale)[1] if stale else None


def rank_of_ours(listings, creator=US):
    return [i + 1 for i, l in enumerate(listings) if l["creator_label"] == creator]


def winning_words(snapshots, since, creator=US):
    """Title words of other people's listings that gained sales after `since`, weighted by sales."""
    window = [s for s in snapshots if _ts(s["ts"]) >= since]
    if len(window) < 2:
        return []
    before = {l["id"]: l["buyer_count"] for l in window[0]["catalog"]["listings"]}
    words = Counter()
    for l in window[-1]["catalog"]["listings"]:
        gained = l["buyer_count"] - before.get(l["id"], 0)
        if gained > 0 and l["creator_label"] != creator:
            for w in set(re.findall(r"[a-z]{3,}", l["name"].lower())) - FILLER:
                words[w] += gained
    return words.most_common(12)


def _search(query):
    req = urllib.request.Request(CATALOG + urllib.parse.quote(query), headers={"User-Agent": "dark-matter"})
    return json.load(urllib.request.urlopen(req, timeout=20))["listings"]


def main():
    snapshots = [json.loads(line) for line in open("data/catalog.jsonl")]
    now = datetime.now(timezone.utc)
    ours = [l for l in snapshots[-1]["catalog"]["listings"] if l["creator_label"] == US]
    versions = {l["id"]: title_versions(snapshots, l["id"]) for l in ours}
    print(f"== Our titles ({now:%H:%M} UTC)")
    for l in ours:
        v = versions[l["id"]][-1]
        print(f"  {v['sales']} sales in {int((now - v['since']).total_seconds() // 60)} min | {l['price']} cr | {l['name']}")
    print("== Search: where we show up")
    for q in BUYER_QUERIES:
        found = _search(q)
        print(f"  {q!r:18} {len(found):3} results, ours at {rank_of_ours(found)}")
    print("== Words in titles that sold in the last hour (not ours)")
    print("  " + ", ".join(f"{w} {n}" for w, n in winning_words(snapshots, now - timedelta(hours=1))))
    pick = choose_next(versions, now)
    print("== Change next:", next(l["name"] for l in ours if l["id"] == pick) if pick else "nothing yet (titles too new or selling)")


if __name__ == "__main__":
    main()
