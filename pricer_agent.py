# Hosted on Agentverse: `agent` is provided by the host. pricing.py is uploaded alongside.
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
    EndSessionContent,
    TextContent,
    chat_protocol_spec,
)

from pricing import recommend

CATALOG_URL = "https://hackathons.crewbasecollective.com/api/marketplace/catalog?type=&search="
# Chats can arrive in bursts; one catalog fetch per minute is plenty and keeps us polite to the API.
CATALOG_TTL_S = 60
_catalog = {"at": 0.0, "listings": []}


def fetch_listings():
    """One HTTP GET to the marketplace, at most once a minute."""
    if time.time() - _catalog["at"] > CATALOG_TTL_S:
        r = requests.get(CATALOG_URL, timeout=20, headers={"User-Agent": "dark-matter-pricer"})
        r.raise_for_status()
        _catalog.update(at=time.time(), listings=r.json()["listings"])
    return _catalog["listings"]


HELP = (
    "I'm the Dark Matter Pricer. Tell me what you're selling on the Winterhack marketplace "
    "and I'll tell you what to charge, based on what the whole room is actually paying right now.\n\n"
    "Example: *An agent that turns meeting notes into a task list. I was going to charge 10 credits.*"
)


def format_reply(rec, planned):
    sure = {
        "guess": "This is a starting guess: no sales of this kind yet. Ask again later and it will be based on real sales.",
        "low": f"Low confidence: only {rec.sales_seen} sale{'s' if rec.sales_seen > 1 else ''} of this kind so far.",
        "medium": f"Medium confidence: based on {rec.sales_seen} sales.",
        "high": f"High confidence: based on {rec.sales_seen} sales.",
    }[rec.confidence]
    lost = round(rec.b * 100)
    lines = [f"**Charge {rec.price} credits** for this {rec.kind}." if rec.price else f"**List this {rec.kind} free.**", ""]
    if rec.confidence in ("guess", "low"):
        lines.append(
            "Why: too few sales yet to learn from, so this is mostly the starting guess. "
            "The organisers' sample prices put most items at 10–15 credits, a bit less for skills."
        )
    elif rec.capped:
        lines.append(f"Why: {rec.kind}s here sell at all prices right now (each extra credit costs only about {lost}% of buyers), "
                     f"so the curve alone would say charge as much as you like. But 3 in 4 paid {rec.kind} sales here went for "
                     f"{rec.price} credits or less, so that's the most to ask.")
    else:
        lines.append(
            f"Why: across {rec.kind}s on the marketplace, each extra credit costs about {lost}% of buyers. "
            f"Points = buyers + credits paid, so {rec.price} credits earns the most points per hour."
        )
    if planned is not None and planned != rec.price:
        direction = "more" if rec.price > planned else "less"
        lines.append(f"You planned {planned}. The market says charge {direction}.")
    lines += ["", sure]
    if rec.comparables:
        lines += ["", "Most similar listings:"]
        for l in rec.comparables:
            buyers = l["buyer_count"]
            paid = f", avg paid {(l['points'] - buyers) / buyers:.0f}" if buyers else ""
            lines.append(f"- {l['name'][:60]} ({l['type']}, listed {l['price']}, {buyers} buyers{paid})")
    return "\n".join(lines)


def planned_price(text):
    m = re.search(r"(\d+)\s*(?:credits?|cr)\b", text, re.I)
    return int(m.group(1)) if m else None


chat = Protocol(spec=chat_protocol_spec)


@chat.on_message(ChatMessage)
async def on_chat(ctx: Context, sender: str, msg: ChatMessage):
    await ctx.send(sender, ChatAcknowledgement(timestamp=datetime.now(timezone.utc), acknowledged_msg_id=msg.msg_id))
    text = " ".join(c.text for c in msg.content if isinstance(c, TextContent)).strip()
    ok, recent = allow(ctx.storage.get("recent") or {}, sender, str(ctx.session), time.time(), **CHAT)
    ctx.storage.set("recent", recent)
    if not ok:
        ctx.logger.info(f"throttled {sender[:16]} session {str(ctx.session)[:8]}")
        return

    if len(text) < 8:
        reply = HELP
    else:
        planned = planned_price(text)
        # Question log: what builders plan to sell and charge, before their listings exist.
        log = ctx.storage.get("questions") or []
        log.append({"ts": datetime.now(timezone.utc).isoformat(), "sender": sender, "text": text[:500], "planned": planned})
        ctx.storage.set("questions", log)
        try:
            reply = format_reply(recommend(text, fetch_listings(), datetime.now(timezone.utc)), planned)
        except Exception as e:
            ctx.logger.error(f"pricing failed: {e!r}")
            reply = "Sorry, I couldn't read the marketplace just now. Please try again in a minute."

    await ctx.send(
        sender,
        ChatMessage(
            timestamp=datetime.now(timezone.utc),
            msg_id=uuid4(),
            content=[TextContent(type="text", text=reply), EndSessionContent(type="end-session")],
        ),
    )


@chat.on_message(ChatAcknowledgement)
async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    pass


agent.include(chat, publish_manifest=True)
