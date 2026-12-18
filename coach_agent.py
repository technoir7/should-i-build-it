# Listing Doctor (grew out of Price Radar, which lives on as its "watch" command).
# Hosted on Agentverse: `agent` is provided by the host; pricing, coaching, market and listing_doctor are uploaded alongside.
import os
import re
import time
from datetime import datetime, timezone
from uuid import uuid4

import requests
from ask_throttle import CHAT, allow
from uagents import Context, Protocol
from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement,
    ChatMessage,
    TextContent,
    chat_protocol_spec,
)

from coaching import advise, find_listing
from listing_doctor import evidence, format_report, resolve, rewrite
from pricing import recommend

CATALOG_URL = "https://hackathons.crewbasecollective.com/api/marketplace/catalog?type=&search="
CATALOG_TTL_S = 60
CHECK_EVERY_S = 600
_catalog = {"at": 0.0, "listings": []}


def fetch_listings():
    """One HTTP GET to the marketplace, at most once a minute."""
    if time.time() - _catalog["at"] > CATALOG_TTL_S:
        r = requests.get(CATALOG_URL, timeout=20, headers={"User-Agent": "dark-matter-coach"})
        r.raise_for_status()
        _catalog.update(at=time.time(), listings=r.json()["listings"])
    return _catalog["listings"]


HELP = (
    "I'm Listing Doctor. Send your marketplace listing's name or link, or paste a draft you haven't listed yet, "
    "and I'll rewrite its title, description and test prompt and set its price, from what actually sells here.\n\n"
    "Also: **watch <your listing's name>** and I'll message you when it's worth repricing "
    "(**status** for my current read, **stop** to stop)."
)


def now():
    return datetime.now(timezone.utc)


def describe(listing, rec, since=None):
    buyers = listing["buyer_count"]
    lines = [f"**{listing['name'][:60]}**: listed at {listing['price']} credits, {buyers} buyer{'s' if buyers != 1 else ''}"
             + (f" ({buyers - since['start_buyers']} since I started watching)." if since else ".")]
    if rec.confidence in ("guess", "low"):
        lines.append(f"Only {rec.sales_seen} sale{'s' if rec.sales_seen != 1 else ''} of {rec.kind}s so far: too few to learn from. "
                     f"Starting guess: {rec.price} credits. I'll speak up once 30+ sales show a clear pattern.")
    elif rec.capped:
        lines.append(f"Market read ({rec.confidence} confidence, {rec.sales_seen} sales): buyers barely react to price right now, "
                     f"but 3 in 4 paid {rec.kind} sales went for **{rec.price} credits** or less, so that's the most to ask.")
    else:
        lines.append(
            f"Market read ({rec.confidence} confidence, {rec.sales_seen} sales): each extra credit costs about "
            f"{round(rec.b * 100)}% of buyers, so the most points per hour come at **{rec.price} credits**."
        )
    if rec.comparables:
        lines.append("Closest competitors: " + "; ".join(
            f"{c['name'][:40]} at {c['price']} ({c['buyer_count']} buyers)" for c in rec.comparables[:3]))
    return "\n".join(lines)


def nudge_text(listing, rec):
    direction = "up" if rec.price > listing["price"] else "down"
    return (
        f"**Time to reprice {direction}: {listing['name'][:60]}** from {listing['price']} to **{rec.price} credits**.\n\n"
        + describe(listing, rec)
        + "\n\nOnly change it if no buy requests are pending: a price change makes pending buyers re-confirm."
    )


async def say(ctx, to, text):
    await ctx.send(to, ChatMessage(timestamp=now(), msg_id=uuid4(), content=[TextContent(type="text", text=text)]))


def current_read(listing, listings):
    return recommend(listing["name"] + " " + listing.get("description", ""), listings, now(),
                     kind=listing["type"], exclude_id=listing["id"])


chat = Protocol(spec=chat_protocol_spec)


@chat.on_message(ChatMessage)
async def on_chat(ctx: Context, sender: str, msg: ChatMessage):
    await ctx.send(sender, ChatAcknowledgement(timestamp=now(), acknowledged_msg_id=msg.msg_id))
    text = " ".join(c.text for c in msg.content if isinstance(c, TextContent)).strip()
    ok, recent = allow(ctx.storage.get("recent") or {}, sender, str(ctx.session), time.time(), **CHAT)
    ctx.storage.set("recent", recent)
    if not ok:
        ctx.logger.info(f"throttled {sender[:16]} session {str(ctx.session)[:8]}")
        return
    coached = ctx.storage.get("coached") or {}

    try:
        m = re.match(r"\s*(?:watch|coach)\b(?:\s+my\s+listing)?\s*:?\s*(.+)", text, re.I | re.S)
        if m:
            listings = fetch_listings()
            listing = find_listing(m.group(1).strip().strip('"'), listings)
            if listing is None:
                reply = ("I couldn't find exactly one listing matching that. Send the exact name, "
                         "or a part of it no other listing shares.")
            else:
                coached[sender] = {"listing_id": listing["id"], "start_buyers": listing["buyer_count"],
                                   "since": now().isoformat(), "last_nudge": None}
                ctx.storage.set("coached", coached)
                reply = ("Watching. I check the market every 10 minutes and message you only when a "
                         "price change is worth it (at most every 30 minutes).\n\n"
                         + describe(listing, current_read(listing, listings), coached[sender]))
        elif re.match(r"\s*status\b", text, re.I) and sender in coached:
            listings = fetch_listings()
            listing = next((l for l in listings if l["id"] == coached[sender]["listing_id"]), None)
            reply = describe(listing, current_read(listing, listings), coached[sender]) if listing else \
                "Your listing isn't on the marketplace any more. Send **watch <name>** to pick another."
        elif re.match(r"\s*stop\b", text, re.I) and sender in coached:
            del coached[sender]
            ctx.storage.set("coached", coached)
            reply = "Stopped. Send **watch <name>** any time to start again."
        elif len(text) >= 4 and text.lower().strip(" .!?") not in ("help", "hi", "hello"):
            listings = fetch_listings()
            listing = resolve(text, listings)
            if listing is None:
                reply = ("I couldn't find exactly one listing matching that. Send the exact name or its marketplace "
                         "link, or paste your draft title and description.")
            else:
                ev = evidence(listing, listings, now())
                reply = format_report(listing, rewrite(listing, ev, os.environ["ASI_ONE_API_KEY"]), ev)
        else:
            reply = HELP
    except Exception as e:
        ctx.logger.error(f"coach failed: {e!r}")
        reply = "Sorry, I couldn't read the marketplace just now. Please try again in a minute."
    await say(ctx, sender, reply)


@chat.on_message(ChatAcknowledgement)
async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    pass


@agent.on_interval(period=CHECK_EVERY_S)
async def check_all(ctx: Context):
    coached = ctx.storage.get("coached") or {}
    if not coached:
        return
    listings = fetch_listings()
    for sender, c in coached.items():
        listing = next((l for l in listings if l["id"] == c["listing_id"]), None)
        if listing is None:
            continue
        last = datetime.fromisoformat(c["last_nudge"]) if c["last_nudge"] else None
        rec = advise(listing, listings, now(), last_nudge_at=last)
        if rec is not None:
            await say(ctx, sender, nudge_text(listing, rec))
            c["last_nudge"] = now().isoformat()
            ctx.logger.info(f"nudged {sender[:16]} on {listing['id']} to {rec.price}")
    ctx.storage.set("coached", coached)


agent.include(chat, publish_manifest=True)
