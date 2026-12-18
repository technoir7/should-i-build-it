"""Prove the free trial's pay-per-answer path end to end: use up the trial, pay the request, get the answer.

Runs on the throwaway chat tester (its wallet is funded from the Dorado faucet). Testnet only.
Usage: .venv/bin/python pay_probe.py TRIAL_AGENT_ADDRESS
"""

import sys
import time

from agentverse import call, deploy, ensure_agent, latest_logs, load_env

TESTER_NAME = "dark-matter-chat-tester"
QUESTIONS = ["What's selling right now?", "Which price band sells most?", "What's crowded?",
             "What should I buy? Project: an agent that plans trips."]


def tester_code(target):
    return f'''
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4
from cosmpy.aerial.client import LedgerClient, NetworkConfig
from uagents import Context, Protocol
from uagents_core.contrib.protocols.chat import ChatAcknowledgement, ChatMessage, TextContent, chat_protocol_spec
from uagents_core.contrib.protocols.payment import (CommitPayment, CompletePayment, CancelPayment, RejectPayment,
                                                    RequestPayment, payment_protocol_spec)

TARGET = {target!r}
QUESTIONS = {QUESTIONS!r}
chat = Protocol(spec=chat_protocol_spec)
pay = Protocol(spec=payment_protocol_spec, role="buyer")

@chat.on_message(ChatMessage)
async def on_reply(ctx: Context, sender: str, msg: ChatMessage):
    for c in msg.content:
        if isinstance(c, TextContent):
            ctx.logger.info("REPLY " + c.text[:160].replace("\\n", " | "))
    await ctx.send(sender, ChatAcknowledgement(timestamp=datetime.now(timezone.utc), acknowledged_msg_id=msg.msg_id))

@chat.on_message(ChatAcknowledgement)
async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    pass

@pay.on_message(RequestPayment)
async def on_request(ctx: Context, sender: str, msg: RequestPayment):
    funds = next((f for f in msg.accepted_funds if f.currency == "FET"), None)
    if sender != TARGET or funds is None or Decimal(funds.amount) > Decimal("0.1"):
        await ctx.send(sender, RejectPayment(reason="unexpected"))
        return
    ledger = LedgerClient(NetworkConfig.fetchai_stable_testnet())
    tx = ledger.send_tokens(msg.recipient, int(Decimal(funds.amount) * 10**18), "atestfet", agent.wallet)
    tx.wait_to_complete()
    ctx.logger.info(f"PAID {{funds.amount}} tx={{tx.tx_hash}}")
    await ctx.send(sender, CommitPayment(funds=funds, recipient=msg.recipient, transaction_id=tx.tx_hash,
                                         reference=msg.reference, description=msg.description))

@pay.on_message(CompletePayment)
async def on_complete(ctx: Context, sender: str, msg: CompletePayment):
    ctx.logger.info(f"COMPLETE {{msg.transaction_id}}")

@pay.on_message(CancelPayment)
async def on_cancel(ctx: Context, sender: str, msg: CancelPayment):
    ctx.logger.info(f"CANCEL {{msg.reason}}")

agent.include(chat)
agent.include(pay)

@agent.on_interval(period=15.0)  # slower than the trial's 10 s loop guard
async def ask(ctx: Context):
    i = ctx.storage.get("i") or 0
    if i >= len(QUESTIONS):
        return
    ctx.storage.set("i", i + 1)
    await ctx.send(TARGET, ChatMessage(timestamp=datetime.now(timezone.utc), msg_id=uuid4(),
                   content=[TextContent(type="text", text=QUESTIONS[i])]))
    ctx.logger.info(f"SENT {{i}}")
'''


if __name__ == "__main__":
    target = sys.argv[1]
    load_env()
    address = ensure_agent(TESTER_NAME)
    deploy(address, {"agent.py": tester_code(target)})
    lines = []
    for _ in range(25):
        time.sleep(8)
        logs = latest_logs(address)
        lines = logs[:next((i for i, l in enumerate(logs) if "SENT 0" in l), len(logs))]
        if any("COMPLETE" in l or "CANCEL" in l for l in lines) and sum("REPLY" in l for l in lines) >= 5:
            break
    print("\n".join(reversed([l for l in lines if any(k in l for k in ("SENT", "REPLY", "PAID", "COMPLETE", "CANCEL", "rror"))])))
    call("POST", f"/agents/{address}/stop")
