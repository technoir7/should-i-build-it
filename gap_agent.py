# Hosted on Agentverse: `agent` is provided by the host. gaps.py, sources.py, gap_search.py uploaded alongside.
# Keys arrive as Agentverse secrets, which the host exposes as environment variables.
import time
import os
from datetime import datetime, timezone
from uuid import uuid4

from ask_throttle import CHAT, allow
from uagents import Context, Protocol
from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement,
    ChatMessage,
    EndSessionContent,
    TextContent,
    chat_protocol_spec,
)

from gap_search import find_gaps, search_terms

STRENGTH = {3: "would pay", 2: "looking for a tool", 1: "complaint", 0: "mention"}
HELP = (
    "I'm the Dark Matter Gap Finder. Give me a product area and I'll find what people keep complaining "
    "about that nobody solves well, with real quotes checked word for word, from Hacker News, GitHub, "
    "Stack Overflow and six developer forums.\n\nExample: *invoice automation*"
)


def format_reply(r):
    lines = [f"**Unmet needs around \"{r['topic']}\"**",
             f"Read {r['posts_read']} posts; the AI proposed {r['proposed']} needs and "
             f"{r['verified']} quotes passed a word-for-word check against their post."]
    if r["failed_sources"]:
        lines.append(f"Couldn't reach: {', '.join(r['failed_sources'])}.")
    if not r["needs"]:
        lines += ["", "No unmet needs with checked quotes. Try a broader or differently worded area."]
    for i, n in enumerate(r["needs"], 1):
        e = n["evidence"][0]
        lines += ["", f"**{i}. {n['need']}**: {n['count']} post{'s' if n['count'] > 1 else ''}, "
                      f"strongest signal: {STRENGTH[n['strength']]}"
                      + (f", {n['pays']} say they'd pay" if n["pays"] else ""),
                  f"> \"{e['quote']}\"", f"{e['source']}, {e['created_at'][:10]}: {e['url']}"]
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
    if len(text) < 3:
        reply = HELP
    else:
        try:
            key = os.environ["ASI_ONE_API_KEY"]
            topic = search_terms(text, key)
            result = find_gaps(topic, key, os.environ.get("GITHUB_TOKEN"), os.environ.get("STACK_EXCHANGE_KEY"))
            ctx.logger.info(f"gaps topic={topic!r} posts={result['posts_read']} verified={result['verified']}")
            reply = format_reply(result)
        except Exception as e:
            ctx.logger.error(f"gap search failed: {e!r}")
            reply = "Sorry, the search failed just now. Please try again in a minute."
    await ctx.send(sender, ChatMessage(timestamp=datetime.now(timezone.utc), msg_id=uuid4(),
                                       content=[TextContent(type="text", text=reply), EndSessionContent(type="end-session")]))


@chat.on_message(ChatAcknowledgement)
async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    pass


agent.include(chat, publish_manifest=True)
