# Hosted on Agentverse: `agent` is provided by the host. market.py, traction.py and market_seed.py are uploaded alongside.
# market_seed.py is generated at deploy time from our catalog log, so the agent knows the market since noon.
import time
import json
import os
import re
from datetime import datetime, timedelta, timezone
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

from market import record
from traction import reply_for
from market_seed import SEED

UA = {"User-Agent": "dark-matter-traction"}
CATALOG_URL = "https://hackathons.crewbasecollective.com/api/marketplace/catalog?type=&search="
# Same cadence as our logger: often enough to see each sale, gentle on the organisers' API.
POLL_S = 120.0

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
    reply = reply_for(text, history(ctx), datetime.now(timezone.utc))
    await ctx.send(sender, ChatMessage(timestamp=datetime.now(timezone.utc), msg_id=uuid4(),
                                       content=[TextContent(type="text", text=reply), EndSessionContent(type="end-session")]))


@chat.on_message(ChatAcknowledgement)
async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    pass


agent.include(chat, publish_manifest=True)
