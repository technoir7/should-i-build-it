# Dark Matter front desk. Hosted on Agentverse: `agent` is provided by the host.
# Takes "Should I build X?", hires the Dark Matter Scout for it, and pays the Scout per verdict over
# the Fetch.ai payment protocol with testnet FET, so the person sees agents hiring and paying agents.
import time
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

from cosmpy.aerial.client import LedgerClient, NetworkConfig
from uagents import Context, Protocol
from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement,
    ChatMessage,
    TextContent,
    chat_protocol_spec,
)
from uagents_core.contrib.protocols.payment import (
    CancelPayment,
    CommitPayment,
    CompletePayment,
    RejectPayment,
    RequestPayment,
    payment_protocol_spec,
)

from ask_throttle import allow
from payments import DENOM, EXPLORER, SCOUT, split_ref, tag_ref, to_atestfet
from relay import outgoing

# The most the desk will pay per question; a request above this is refused, not paid.
MAX_PER_QUESTION_FET = Decimal("0.05")
HELP = (
    "I'm **Should I Build It & What to Charge**. Ask **\"Should I build X?\"** and I hire our Scout to research it, paying it "
    "per answer in FET over the Fetch.ai payment protocol. You get GO or NO-GO, why the gap exists, the evidence, "
    "and what to charge, plus the payment receipt.\n\nExample: *Should I build a snow-removal booking agent?*"
)


def now():
    return datetime.now(timezone.utc)


async def say(ctx, address, text):
    await ctx.send(address, ChatMessage(timestamp=now(), msg_id=uuid4(), content=[TextContent(type="text", text=text)]))


def load(ctx, key):
    return ctx.storage.get(key) or {}


async def tell(ctx, ref, body):
    """Send the asker of `ref` the next part of their report (see relay.outgoing)."""
    to = load(ctx, "asks")[ref]
    sent = load(ctx, "sent")
    sent[ref], text = outgoing(sent.get(ref, []), body, to)
    ctx.storage.set("sent", sent)
    await say(ctx, to, text)


chat = Protocol(spec=chat_protocol_spec)


@chat.on_message(ChatMessage)
async def on_chat(ctx: Context, sender: str, msg: ChatMessage):
    await ctx.send(sender, ChatAcknowledgement(timestamp=now(), acknowledged_msg_id=msg.msg_id))
    text = " ".join(c.text for c in msg.content if isinstance(c, TextContent)).strip()
    asks = load(ctx, "asks")  # ref -> person who asked

    if sender == SCOUT:
        ref, body = split_ref(text)
        if ref in asks:
            await tell(ctx, ref, body)
        return
    if len(text) < 8:
        await say(ctx, sender, HELP)
        return
    ok, recent = allow(ctx.storage.get("recent") or {}, sender, str(ctx.session), time.time())
    ctx.storage.set("recent", recent)
    if not ok:
        ctx.logger.info(f"throttled {sender[:16]} session {str(ctx.session)[:8]}")
        return
    ref = uuid4().hex[:8]
    asks[ref] = sender
    ctx.storage.set("asks", asks)
    await say(ctx, SCOUT, tag_ref(ref, text))
    await tell(ctx, ref, "Hiring our Scout for this and paying it over the Fetch.ai payment "
                         "protocol. Research takes 10-30 seconds; rival checks follow.")


@chat.on_message(ChatAcknowledgement)
async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    pass


pay = Protocol(spec=payment_protocol_spec, role="buyer")


@pay.on_message(RequestPayment)
async def on_request(ctx: Context, sender: str, msg: RequestPayment):
    asks = load(ctx, "asks")
    funds = next((f for f in msg.accepted_funds if f.currency == "FET"), None)
    if sender != SCOUT or msg.reference not in asks or funds is None or Decimal(funds.amount) > MAX_PER_QUESTION_FET:
        await ctx.send(sender, RejectPayment(reason="unexpected payment request"))
        return
    # Hosted agents' built-in ledger is mainnet; our FET is on the Dorado testnet.
    ledger = LedgerClient(NetworkConfig.fetchai_stable_testnet())
    tx = ledger.send_tokens(msg.recipient, to_atestfet(funds.amount), DENOM, agent.wallet)
    tx.wait_to_complete()
    ctx.logger.info(f"paid {funds.amount} FET for ref={msg.reference} tx={tx.tx_hash}")
    receipts = load(ctx, "receipts")
    receipts[msg.reference] = {"tx": tx.tx_hash, "amount": funds.amount}
    ctx.storage.set("receipts", receipts)
    await ctx.send(sender, CommitPayment(funds=funds, recipient=msg.recipient, transaction_id=tx.tx_hash,
                                         reference=msg.reference, description=msg.description))


@pay.on_message(CompletePayment)
async def on_complete(ctx: Context, sender: str, msg: CompletePayment):
    receipts = load(ctx, "receipts")
    ref = next((r for r, v in receipts.items() if v["tx"] == msg.transaction_id), None)
    asks = load(ctx, "asks")
    if ref in asks:
        await tell(ctx, ref, f"**Paid** the Scout {receipts[ref]['amount']} testnet FET; it checked the payment "
                             f"on-chain and accepted. Receipt: {EXPLORER}{msg.transaction_id}")


@pay.on_message(CancelPayment)
async def on_cancel(ctx: Context, sender: str, msg: CancelPayment):
    ctx.logger.error(f"Scout cancelled payment {msg.transaction_id}: {msg.reason}")
    receipts = load(ctx, "receipts")
    ref = next((r for r, v in receipts.items() if v["tx"] == msg.transaction_id), None)
    asks = load(ctx, "asks")
    if ref in asks:
        await tell(ctx, ref, f"The Scout couldn't verify my payment ({msg.reason}). Please ask again.")


agent.include(chat, publish_manifest=True)
agent.include(pay, publish_manifest=True)
