# Hosted on Agentverse: `agent` is provided by the host. market.py and market_seed.py are uploaded alongside.
# market_seed.py is generated at deploy time from our catalog log, so the agent knows the market since noon.
import json
import os
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import requests
from uagents import Context, Protocol
from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement,
    ChatMessage,
    EndSessionContent,
    TextContent,
    chat_protocol_spec,
)

from market import record, sales_between, summary, to_csv
from market_seed import SEED

CATALOG_URL = "https://hackathons.crewbasecollective.com/api/marketplace/catalog?type=&search="
ASI_URL = "https://api.asi1.ai/v1/chat/completions"
UA = {"User-Agent": "dark-matter-market-data"}
# Same cadence as our logger: often enough to see each sale, gentle on the organisers' API.
POLL_S = 120.0

HELP = (
    "I hold every listing, price and sale on the Winterhack marketplace since noon, updated every 2 minutes.\n\n"
    "Ask me things like:\n"
    "- *What's selling in the last 30 minutes?*\n"
    "- *Which price band gets the most buyers?*\n"
    "- *Is anyone selling a pricing tool, and how is it doing?*\n"
    "- *What's crowded and what's empty?*\n\n"
    "Or send **summary** for the numbers as JSON, or **csv** for every listing as a table."
)


def history(ctx):
    h = ctx.storage.get("history")
    return h if h and h["last_ts"] >= SEED["last_ts"] else json.loads(json.dumps(SEED))


@agent.on_interval(period=POLL_S)
async def poll(ctx: Context):
    r = requests.get(CATALOG_URL, timeout=20, headers=UA)
    r.raise_for_status()
    h = history(ctx)
    record(h, r.json()["listings"], datetime.now(timezone.utc).isoformat())
    ctx.storage.set("history", h)


def table(h, now):
    last30 = sales_between(h, now - timedelta(minutes=30), now)
    last60 = sales_between(h, now - timedelta(minutes=60), now)
    rows = sorted(h["listings"].items(), key=lambda kv: -kv[1]["points"])
    return "\n".join(
        f"{e['name'][:80]} | {e['creator']} | {e['type']} | {e['price']} cr | {e['buyers']} buyers | {e['points']} pts"
        f" | +{last30.get(i, 0)} in 30 min | +{last60.get(i, 0)} in 60 min | listed {e['listed_at'][11:16]} UTC"
        for i, e in rows)


def answer(question, h, now):
    prompt = (
        "You answer questions about a hackathon marketplace where builders sell agents and skills for credits. "
        "Points = buyers + credits paid. Use ONLY the data below and cite the exact numbers and listing names you "
        "rely on. The data has no buyer identities: if asked who bought, say so. If the data can't answer, say what "
        "it can answer instead. Keep it under 200 words, plain language, times in UTC.\n\n"
        f"Now: {now.isoformat()}\n\nSUMMARY\n{json.dumps(summary(h, now))}\n\n"
        f"ALL LISTINGS (name | creator | type | price | buyers | points | recent buyers | listed)\n{table(h, now)}\n\n"
        f"QUESTION: {question}"
    )
    r = requests.post(ASI_URL, timeout=90, headers={**UA, "Authorization": f"Bearer {os.environ['ASI_ONE_API_KEY']}"},
                      json={"model": "asi1-mini", "temperature": 0, "messages": [{"role": "user", "content": prompt}]})
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"].strip()


chat = Protocol(spec=chat_protocol_spec)


@chat.on_message(ChatMessage)
async def on_chat(ctx: Context, sender: str, msg: ChatMessage):
    await ctx.send(sender, ChatAcknowledgement(timestamp=datetime.now(timezone.utc), acknowledged_msg_id=msg.msg_id))
    text = " ".join(c.text for c in msg.content if isinstance(c, TextContent)).strip()
    h, now = history(ctx), datetime.now(timezone.utc)
    word = text.lower().strip(" .!?*")
    if len(text) < 4 or word in ("help", "hi", "hello"):
        reply = HELP
    elif word == "csv":
        reply = "```csv\n" + to_csv(h) + "```"
    elif word in ("summary", "json"):
        reply = "```json\n" + json.dumps(summary(h, now), indent=1) + "\n```"
    else:
        try:
            reply = answer(text, h, now) + f"\n\n_Data: {len(h['listings'])} listings, {h['first_ts'][11:16]}–{h['last_ts'][11:16]} UTC._"
        except Exception as e:
            ctx.logger.error(f"answer failed: {e!r}")
            reply = "Sorry, I couldn't work that out just now. Try again, or send **summary** for the raw numbers."
    await ctx.send(sender, ChatMessage(timestamp=datetime.now(timezone.utc), msg_id=uuid4(),
                                       content=[TextContent(type="text", text=reply), EndSessionContent(type="end-session")]))


@chat.on_message(ChatAcknowledgement)
async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    pass


agent.include(chat, publish_manifest=True)
