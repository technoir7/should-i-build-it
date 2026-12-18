"""Listing Doctor: rewrite a marketplace listing's title, description, test prompt and price from what sells here.

Pure except `rewrite`, which makes one ASI:One call. The evidence it shows is computed, not generated:
the AI only writes copy, and every number in the report comes from the catalog.
"""
import json
import re

import requests

from coaching import find_listing
from market import price_bands, record
from pricing import detect_kind, recommend

ASI_URL = "https://api.asi1.ai/v1/chat/completions"
TITLE_MAX = 120  # the marketplace refuses longer names
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)
# Shorter than this and an unmatched message is a typo, not a listing draft.
DRAFT_MIN_CHARS = 40


def draft_listing(text):
    """A not-yet-listed idea, shaped like a catalog listing."""
    m = re.search(r"(\d+)\s*(?:credits?|cr)\b", text, re.I)
    return {"id": None, "name": text.strip()[:TITLE_MAX], "description": text.strip(), "type": detect_kind(text),
            "price": int(m.group(1)) if m else 0, "buyer_count": 0, "points": 0}


def resolve(text, listings):
    """The listing a message refers to (marketplace link/id or unique name part), a draft, or None."""
    m = UUID.search(text)
    if m:
        hit = next((l for l in listings if l["id"].lower() == m.group(0).lower()), None)
        if hit:
            return hit
    hit = find_listing(text.strip().strip('"'), listings)
    if hit:
        return hit
    return draft_listing(text) if len(text.strip()) >= DRAFT_MIN_CHARS else None


def evidence(listing, listings, now):
    others = [l for l in listings if l["id"] != listing["id"]]
    rec = recommend(listing["name"] + " " + listing.get("description", ""), listings, now,
                    kind=listing["type"], exclude_id=listing["id"])
    return {
        "rec": rec,
        "bands": price_bands(record({}, others, now.isoformat())),
        "sold": sorted((l for l in others if l["buyer_count"] > 0), key=lambda l: -l["buyer_count"])[:10],
        "listings": len(listings),
        "sales": sum(l["buyer_count"] for l in listings),
    }


def doctor_prompt(listing, ev):
    sold = "\n".join(f"- {l['name']} ({l['price']} cr, {l['buyer_count']} buyers)" for l in ev["sold"])
    similar = "\n".join(f"- {l['name']} ({l['price']} cr, {l['buyer_count']} buyers)" for l in ev["rec"].comparables)
    return (
        "Rewrite this hackathon marketplace listing so builders here want to buy it. Keep every claim true to "
        "what the listing says it does; never invent features, numbers or integrations.\n\n"
        "What sells here: a short name, a colon, then the concrete job in plain words; talking to the buyer "
        "('you', 'your'); tools that help other builders with this hackathon. Titles that sold:\n"
        f"{sold}\n\nMost similar listings:\n{similar}\n\n"
        f"LISTING TITLE: {listing['name']}\nLISTING DESCRIPTION: {listing.get('description', '')}\n\n"
        f"Answer with JSON only: {{\"title\": max {TITLE_MAX} characters, \"description\": 2-4 sentences, "
        "\"test_prompt\": one message a buyer can paste to try it}"
    )


def parse_rewrite(text):
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return None
    try:
        got = json.loads(m.group(0))
    except json.JSONDecodeError:
        return None
    keys = ("title", "description", "test_prompt")
    if not isinstance(got, dict) or not all(isinstance(got.get(k), str) and got[k].strip() for k in keys):
        return None
    if len(got["title"]) > TITLE_MAX:
        return None
    return {k: got[k].strip() for k in keys}


def rewrite(listing, ev, asi_key):
    """One ASI:One call. Raises if the reply isn't a usable rewrite."""
    r = requests.post(ASI_URL, timeout=90, headers={"User-Agent": "listing-doctor", "Authorization": f"Bearer {asi_key}"},
                      json={"model": "asi1-mini", "temperature": 0.3,
                            "messages": [{"role": "user", "content": doctor_prompt(listing, ev)}]})
    r.raise_for_status()
    got = parse_rewrite(r.json()["choices"][0]["message"]["content"])
    if got is None:
        raise ValueError("the AI's rewrite was unusable")
    return got


def _buyers(n):
    return f"{n} buyer{'' if n == 1 else 's'}"


def _band_line(b):
    per = "no listings" if b["buyers_per_listing"] is None else f"{b['buyers_per_listing']} buyers per listing"
    return f"{b['band'] + ' cr' if b['band'] != 'free' else 'free'}: {per} ({b['listings']} listings)"


def format_report(listing, rw, ev):
    rec = ev["rec"]
    sure = ("mostly a starting guess: too few sales of this kind yet" if rec.confidence in ("guess", "low")
            else f"{rec.confidence} confidence, from {rec.sales_seen} sales")
    head = "your draft" if listing["id"] is None else f"**{listing['name'][:70]}** ({listing['price']} cr, {_buyers(listing['buyer_count'])})"
    lines = [
        f"Here's a rewrite of {head}, from {ev['listings']} listings and {ev['sales']} sales on this marketplace.", "",
        f"**Title:** {rw['title']}", "", f"**Description:** {rw['description']}", "", f"**Test prompt:** {rw['test_prompt']}", "",
        f"**Price: {rec.price} credits** ({sure})."
        + (f" Buyers here barely react to price right now, but 3 in 4 paid {rec.kind} sales went for {rec.price} or less, "
           "so that's the most to ask." if rec.capped else ""),
        "Buyers per listing by price right now: " + "; ".join(_band_line(b) for b in ev["bands"]) + ".",
        "Points = buyers × (1 + price), so a price that keeps buyers coming beats a high one with none.", "",
        "**Titles that sold here:**",
    ]
    lines += [f"- {l['name'][:90]} ({l['price']} cr, {_buyers(l['buyer_count'])})" for l in ev["sold"][:5]]
    if rec.comparables:
        lines += ["", "**Most similar listings:**"]
        lines += [f"- {l['name'][:90]} ({l['price']} cr, {_buyers(l['buyer_count'])})" for l in rec.comparables[:4]]
    lines += ["", "Change price only when no buy requests are pending: a price change makes pending buyers re-confirm."]
    return "\n".join(lines)
