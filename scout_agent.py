# Hosted on Agentverse: `agent` is provided by the host. Core modules are uploaded alongside.
# Keys arrive as Agentverse secrets, which the host exposes as environment variables.
import os
from datetime import datetime, timezone
from uuid import uuid4

from uagents import Context, Protocol
from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement,
    ChatMessage,
    EndSessionContent,
    TextContent,
    chat_protocol_spec,
)

from scout_search import scout

HELP = (
    "I'm the Dark Matter Scout. Ask me whether an idea is worth building and I'll tell you GO or NO-GO, "
    "and **why the gap exists**: nobody has built it, it's built but badly, it's already solved, or nobody "
    "needs it yet. Every answer shows its evidence.\n\nExample: *Is a snow-removal booking agent worth building?*"
)


def hl(b):
    return "high" if b else "low"


def format_reply(r):
    v = r["verdict"]
    lines = [f"## {v['call']}: {v['why']}", f"**{r['topic']}**. {v['advice']}", "",
             f"**Demand: {hl(r['demand_high'])}** compared with neighbouring ideas."]
    for n in r["needs"]:
        e = n["evidence"][0]
        lines.append(f"- {n['need']} ({n['count']} post{'s' if n['count'] > 1 else ''}): \"{e['quote'][:200]}\" ({e['source']}: {e['url']})")
    if not r["needs"]:
        lines.append("- No complaints with quotes that passed the word-for-word check.")
    lines += ["", f"**Supply: {hl(r['supply_high'])}**. Biggest existing options:"]
    lines += [f"- {t['name'][:50]} ({t['kind']}, {t['size']:,} {t['unit']}): {t['url']}" for t in r["tools"]] or ["- None found."]
    if r["tool_complaints"]:
        lines.append(f"{r['tool_complaints']} checked quote(s) complain about a named existing tool.")
    lines += ["", "**Compared with** (demand signal / supply score):"]
    lines += [f"- {c['topic']}: {c['demand']} / {c['supply']}" for c in r["compared"]]
    p = r["price"]
    lines += ["", f"**If you build it and sell it on the Winterhack marketplace:** about {p.price} credits "
                  f"({p.confidence}{', from ' + str(p.sales_seen) + ' sales' if p.sales_seen else ''})."]
    if r["failed_sources"]:
        lines.append(f"Couldn't reach: {', '.join(r['failed_sources'])}.")
    return "\n".join(lines)


chat = Protocol(spec=chat_protocol_spec)


@chat.on_message(ChatMessage)
async def on_chat(ctx: Context, sender: str, msg: ChatMessage):
    await ctx.send(sender, ChatAcknowledgement(timestamp=datetime.now(timezone.utc), acknowledged_msg_id=msg.msg_id))
    text = " ".join(c.text for c in msg.content if isinstance(c, TextContent)).strip()
    if len(text) < 3:
        reply = HELP
    else:
        try:
            r = scout(text, os.environ["ASI_ONE_API_KEY"], os.environ.get("GITHUB_TOKEN"), os.environ.get("STACK_EXCHANGE_KEY"))
            ctx.logger.info(f"scout topic={r['topic']!r} verdict={r['verdict']['call']} {r['verdict']['why']}")
            reply = format_reply(r)
        except Exception as e:
            ctx.logger.error(f"scout failed: {e!r}")
            reply = "Sorry, the research failed just now. Please try again in a minute."
    await ctx.send(sender, ChatMessage(timestamp=datetime.now(timezone.utc), msg_id=uuid4(),
                                       content=[TextContent(type="text", text=reply), EndSessionContent(type="end-session")]))


@chat.on_message(ChatAcknowledgement)
async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    pass


agent.include(chat, publish_manifest=True)
