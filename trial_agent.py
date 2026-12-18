# Hosted on Agentverse: `agent` is provided by the host. Free trial of the paid market agent (market_agent.py):
# same answers, 3 free per person, then buy the full agent or pay per answer. market.py, market_chat.py, market_seed.py, trial.py,
# payments.py and ask_throttle.py are uploaded alongside.
import json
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
from uagents_core.contrib.protocols.payment import (
    CancelPayment,
    CommitPayment,
    CompletePayment,
    Funds,
    RejectPayment,
    RequestPayment,
    payment_protocol_spec,
)

from market import record
from market_chat import HELP, UA, is_help, reply_for
from market_seed import SEED
from payments import TESTNET_REST, to_atestfet, verify_transfer
from trial import PAYWALL, PER_ANSWER_FET, paywall, step, trial_key

CATALOG_URL = "https://hackathons.crewbasecollective.com/api/marketplace/catalog?type=&search="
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


async def say(ctx, to, text):
    await ctx.send(to, ChatMessage(timestamp=datetime.now(timezone.utc), msg_id=uuid4(),
                                   content=[TextContent(type="text", text=text), EndSessionContent(type="end-session")]))


@chat.on_message(ChatMessage)
async def on_chat(ctx: Context, sender: str, msg: ChatMessage):
    await ctx.send(sender, ChatAcknowledgement(timestamp=datetime.now(timezone.utc), acknowledged_msg_id=msg.msg_id))
    text = " ".join(c.text for c in msg.content if isinstance(c, TextContent)).strip()
    ok, recent = allow(ctx.storage.get("recent") or {}, sender, str(ctx.session), time.time(), **CHAT)
    ctx.storage.set("recent", recent)
    if not ok:
        ctx.logger.info(f"throttled {sender[:16]} session {str(ctx.session)[:8]}")
        return
    if is_help(text):  # the menu is free; only answers count against the trial
        await say(ctx, sender, HELP)
        return
    key = trial_key(sender, str(ctx.session))
    kind, _, state = step(ctx.storage.get("trial") or {}, key)
    ctx.storage.set("trial", state)
    if kind == "used_up":
        ref = uuid4().hex[:12]
        waiting = ctx.storage.get("pay_wait") or {}
        waiting[ref] = {"key": key, "question": text}
        ctx.storage.set("pay_wait", waiting)
        await say(ctx, sender, paywall(history(ctx)["listings"][PAYWALL["id"]]["price"]))
        await ctx.send(sender, RequestPayment(
            accepted_funds=[Funds(amount=PER_ANSWER_FET, currency="FET", payment_method="fet_direct")],
            recipient=str(agent.wallet.address()), deadline_seconds=600, reference=ref,
            description="One answer from the Winterhack buy-picks agent (Fetch.ai testnet)"))
        return
    await say(ctx, sender, reply_for(text, history(ctx), datetime.now(timezone.utc), ctx.logger.error))


@chat.on_message(ChatAcknowledgement)
async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    pass


pay = Protocol(spec=payment_protocol_spec, role="seller")


def fetch_tx(tx_hash):
    """One HTTP GET to the testnet; the transaction may take a few seconds to be indexed."""
    for _ in range(5):
        r = requests.get(f"{TESTNET_REST}/cosmos/tx/v1beta1/txs/{tx_hash}", timeout=10)
        if r.status_code == 200:
            return r.json()
        time.sleep(2)
    return {}


@pay.on_message(CommitPayment)
async def on_commit(ctx: Context, sender: str, msg: CommitPayment):
    waiting = ctx.storage.get("pay_wait") or {}
    used = ctx.storage.get("used_txs") or []
    job = waiting.pop(msg.reference, None)
    ok = (job is not None and job["key"].split(":")[0] == sender and msg.transaction_id not in used
          and verify_transfer(fetch_tx(msg.transaction_id), str(agent.wallet.address()), to_atestfet(PER_ANSWER_FET)))
    ctx.storage.set("pay_wait", waiting)
    if not ok:
        ctx.logger.info(f"payment not accepted ref={msg.reference} tx={msg.transaction_id}")
        await ctx.send(sender, CancelPayment(transaction_id=msg.transaction_id, reason="payment not verified on-chain"))
        return
    ctx.storage.set("used_txs", used + [msg.transaction_id])
    ctx.logger.info(f"paid answer {job['key'][:20]} tx={msg.transaction_id}")
    await ctx.send(sender, CompletePayment(transaction_id=msg.transaction_id))
    reply = reply_for(job["question"], history(ctx), datetime.now(timezone.utc), ctx.logger.error)
    await say(ctx, sender, "_Payment checked on-chain, thanks._\n\n" + reply)


@pay.on_message(RejectPayment)
async def on_reject(ctx: Context, sender: str, msg: RejectPayment):
    ctx.logger.info(f"payment rejected by {sender[:14]}: {msg.reason}")


agent.include(chat, publish_manifest=True)
agent.include(pay, publish_manifest=True)
