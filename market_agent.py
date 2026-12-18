# Hosted on Agentverse: `agent` is provided by the host. market.py and market_seed.py are uploaded alongside.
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

from market import PICKS, choose_buys, parse_buy_request, record, sales_between, shortlist, summary, to_csv
from market_seed import SEED

CATALOG_URL = "https://hackathons.crewbasecollective.com/api/marketplace/catalog?type=&search="
ASI_URL = "https://api.asi1.ai/v1/chat/completions"
UA = {"User-Agent": "dark-matter-market-data"}
# Same cadence as our logger: often enough to see each sale, gentle on the organisers' API.
POLL_S = 120.0

HELP = (
    "I hold every listing, price and sale on the Winterhack marketplace since noon, updated every 2 minutes.\n\n"
    "**What should I buy?** Tell me your project (and optionally your seller name and budget) and I'll pick "
    "3 listings from 3 different sellers that fit it, ranked by real sales. Example: *What should I buy? "
    "I'm cs61alab, budget 20. Project: an agent that plans trips.*\n\n"
    "Or ask me things like:\n"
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


BUY_ASK = re.compile(r"\bwhat (?:should|to|could|can) (?:i |we )?buy\b|\b(?:3|three|my) (?:buys|purchases|picks)\b", re.I)


def pick_buys(text, h):
    req = parse_buy_request(text)
    cands = shortlist(h, req["project"], exclude_seller=req["seller"], budget=req["budget"])
    menu = "\n".join(f"{i + 1}. {c['name'][:90]} | seller {c['creator']} | {c['price']} cr | {c['buyers']} buyers | {c['description'][:160]}"
                     for i, c in enumerate(cands))
    prompt = (
        "A hackathon builder must buy 3 listings from 3 DIFFERENT sellers and use them in their project. "
        "From the numbered menu, choose the 3 whose function this project would actually call or build on, from 3 "
        "different sellers. Skip tools whose only job is choosing or testing purchases unless the project is about that. "
        "Between similar options, prefer the one with more buyers (proven to work). "
        'Answer with JSON only: [{"n": <menu number>, "why": "<one sentence on how it helps this project>"}, ...]\n\n'
        f"PROJECT: {req['project']}\n\nMENU:\n{menu}"
    )
    why = {}
    try:
        r = requests.post(ASI_URL, timeout=90, headers={**UA, "Authorization": f"Bearer {os.environ['ASI_ONE_API_KEY']}"},
                          json={"model": "asi1-mini", "temperature": 0, "messages": [{"role": "user", "content": prompt}]})
        r.raise_for_status()
        m = re.search(r"\[.*\]", r.json()["choices"][0]["message"]["content"], re.S)
        for p in json.loads(m.group(0)) if m else []:
            if isinstance(p, dict) and isinstance(p.get("n"), int) and 1 <= p["n"] <= len(cands):
                why[cands[p["n"] - 1]["id"]] = str(p.get("why", ""))[:200]
    except Exception:
        # The picks still come out right without the AI: the code ranks by fit and sales and enforces the rules.
        why = {}
    picks = choose_buys(list(why), cands, req["budget"])
    total = sum(p["price"] for p in picks)
    rule = (f"3 different sellers ✓, {total} credits in total" if len(picks) == PICKS and len({p['creator'] for p in picks}) == PICKS
            else f"only {len(picks)} fit within your budget from different sellers, so you'll need {PICKS - len(picks)} more")
    lines = [f"**Your {PICKS} buys** ({rule}" + (f", within your budget of {req['budget']}" if req["budget"] is not None else "") + "):", ""]
    for i, p in enumerate(picks, 1):
        reason = why.get(p["id"]) or f"One of the better sellers that fits: {p['buyers']} buyer{'s' if p['buyers'] != 1 else ''} so far."
        lines.append(f"{i}. **{p['name'][:90]}** by {p['creator']}: {p['price']} cr, {p['buyers']} buyer{'s' if p['buyers'] != 1 else ''}. {reason}")
    lines += ["", "Buyer counts are real, from the marketplace since noon."
              + (f" Your own listings ({req['seller']}) are left out." if req["seller"] else
                 " Tell me your seller name (\"I'm <name>\") and I'll leave your own listings out.")]
    return "\n".join(lines)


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
    h, now = history(ctx), datetime.now(timezone.utc)
    word = text.lower().strip(" .!?*")
    if len(text) < 4 or word in ("help", "hi", "hello"):
        reply = HELP
    elif word == "csv":
        reply = "```csv\n" + to_csv(h) + "```"
    elif BUY_ASK.search(text):
        reply = pick_buys(text, h)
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
