"""Send one chat message to a hosted agent from a throwaway hosted tester and print the reply.

Usage: .venv/bin/python chat_probe.py AGENT_ADDRESS "message" [replies to wait for, default 1]
"""

import sys
import time

from agentverse import call, deploy, ensure_agent, latest_logs, load_env

TESTER_NAME = "dark-matter-chat-tester"


def tester_code(target, text):
    return f'''
from datetime import datetime, timezone
from uuid import uuid4
from uagents import Context, Protocol
from uagents_core.contrib.protocols.chat import ChatAcknowledgement, ChatMessage, TextContent, chat_protocol_spec

chat = Protocol(spec=chat_protocol_spec)

@chat.on_message(ChatMessage)
async def on_reply(ctx: Context, sender: str, msg: ChatMessage):
    for c in msg.content:
        if isinstance(c, TextContent):
            ctx.logger.info("REPLY " + sender[:16] + " " + c.text.replace("\\n", " | "))
    await ctx.send(sender, ChatAcknowledgement(timestamp=datetime.now(timezone.utc), acknowledged_msg_id=msg.msg_id))

@chat.on_message(ChatAcknowledgement)
async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    ctx.logger.info("ACK")

agent.include(chat)

@agent.on_event("startup")
async def go(ctx: Context):
    await ctx.send({target!r}, ChatMessage(timestamp=datetime.now(timezone.utc), msg_id=uuid4(),
                   content=[TextContent(type="text", text={text!r})]))
    ctx.logger.info("SENT")
'''


if __name__ == "__main__":
    target, text = sys.argv[1], sys.argv[2]
    want = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    load_env()
    address = ensure_agent(TESTER_NAME)
    deploy(address, {"agent.py": tester_code(target, text)})
    lines = []
    for _ in range(30):
        time.sleep(6)
        logs = latest_logs(address)  # Newest first, and they include earlier runs:
        lines = logs[:next((i for i, l in enumerate(logs) if "SENT" in l), 0)]  # keep only this run's.
        # Late replies from an earlier run's target can land after this run's SENT: keep only this target's.
        lines = [l for l in lines if "REPLY" not in l or f"REPLY {target[:16]}" in l]
        if sum("REPLY" in l for l in lines) >= want:
            break
    print("\n".join(l for l in lines if any(k in l for k in ("SENT", "ACK", "REPLY", "rror"))) or "\n".join(lines))
    call("POST", f"/agents/{address}/stop")
