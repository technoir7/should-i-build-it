# Hosted on Agentverse: `agent` is provided by the host. Core modules are uploaded alongside.
# Keys arrive as Agentverse secrets, which the host exposes as environment variables.
#
# Three bought creations do part of the work, each reached over the chat protocol:
#   Need-to-Know Redactor (nianniaw) cleans personal data out of the quotes before we show them;
#   Agent Tester (dbakhru) checks whether the top rival agent actually answers;
#   SiteDoctor (clai74) scores the top rival's GitHub repo.
# Their replies arrive later as ordinary chat messages, so requests are remembered until then, in
# ctx.storage: plain module variables don't survive between messages on the hosted runtime.
import os
import time
from datetime import datetime, timezone
from uuid import uuid4

from ask_throttle import allow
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
    Funds,
    RejectPayment,
    RequestPayment,
    payment_protocol_spec,
)
import requests

from bought import (AGENT_TESTER, REDACTOR, SITEDOCTOR, helper_fallback_note, helper_step, parse_redacted,
                    parse_sitedoctor, parse_tester_report, redact_request, sitedoctor_request, tester_request)
from payments import FRONT_DESK, SCOUT_PRICE_FET, TESTNET_REST, split_ref, tag_ref, to_atestfet, verify_transfer
from scout_search import scout

# Storage keys: "pending" (redaction tag -> {to, result, at, follow_ups, quotes, retried}),
# "redactor_ack_at" (when the Redactor last acknowledged anything),
# "tests" (rival agent address -> waiting askers), "audits" (rival repo -> waiting askers),
# "paid_wait" (ref -> question a partner hasn't paid for yet), "used_txs" (payments already spent).
# An asker ("to") is {"user": address, "ref": str|None}: partner agents tag requests with a ref so
# every reply, follow-ups included, finds its way back to the person they asked for.


def load(ctx, key):
    return ctx.storage.get(key) or {}

HELP = (
    "I'm the Dark Matter Scout. Ask me whether an idea is worth building and I'll tell you GO or NO-GO, "
    "and **why the gap exists**: nobody has built it, it's built but badly, it's already solved, or nobody "
    "needs it yet. Every answer shows its evidence.\n\nExample: *Is a snow-removal booking agent worth building?*"
)


def hl(b):
    return "high" if b else "low"


def credit(h):
    return f"{h['name']} (by {h['creator']})"


def format_reply(r, quotes, follow_ups):
    v = r["verdict"]
    lines = [f"## {v['call']}: {v['why']}", f"**{r['topic']}**. {v['advice']}", "",
             f"**Demand: {hl(r['demand_high'])}** compared with neighbouring ideas."]
    for n, q in zip(r["needs"], quotes):
        e = n["evidence"][0]
        lines.append(f"- {n['need']} ({n['count']} post{'s' if n['count'] > 1 else ''}): \"{q[:200]}\" ({e['source']}: {e['url']})")
    if not r["needs"]:
        lines.append("- No complaints with quotes that passed the word-for-word check.")
    lines += ["", f"**Supply: {hl(r['supply_high'])}**. Biggest existing options:"]
    lines += [f"- {t['name'][:50]} ({t['kind']}, {t['size']:,} {t['unit']}): {t['url']}" for t in r["tools"]] or ["- None found."]
    if r["tool_complaints"]:
        lines.append(f"{r['tool_complaints']} checked quote(s) complain about a named existing tool.")
    lines += ["", "**Compared with** (demand signal / supply score):"]
    lines += [f"- {c['topic']}: {c['demand']} / {c['supply']}" for c in r["compared"]]
    p = r["price"]
    lines += ["", f"**If you build it and sell it on the Winterhack marketplace:** about {p['price']} credits "
                  f"({p['confidence']}{', from ' + str(p['sales_seen']) + ' sales' if p['sales_seen'] else ''})."]
    if r["failed_sources"]:
        lines.append(f"Couldn't reach: {', '.join(r['failed_sources'])}.")
    if follow_ups:
        lines += ["", "Checking the rivals now: " + "; ".join(follow_ups) + ". Results follow in a moment."]
    return "\n".join(lines)


async def say(ctx, address, text):
    await ctx.send(address, ChatMessage(timestamp=datetime.now(timezone.utc), msg_id=uuid4(),
                                        content=[TextContent(type="text", text=text)]))


async def say_to(ctx, to, text):
    await say(ctx, to["user"], tag_ref(to["ref"], text) if to.get("ref") else text)


async def finish(ctx, tag, cleaned):
    pending = load(ctx, "pending")
    p = pending.pop(tag, None)
    ctx.storage.set("pending", pending)
    if p is None:
        ctx.logger.info(f"no pending answer for tag {tag}")
        return
    r = p["result"]
    raw = [n["evidence"][0]["quote"] for n in r["needs"]]
    quotes = cleaned if cleaned and len(cleaned) == len(raw) else raw
    text = format_reply(r, quotes, p["follow_ups"])
    if raw:
        acked = (ctx.storage.get("redactor_ack_at") or 0) >= p["at"]
        text += ("\n\nQuotes cleaned of personal data by " + credit(REDACTOR) + "." if quotes is cleaned else
                 "\n\n" + helper_fallback_note(credit(REDACTOR), acked) + ", so quotes are shown as publicly posted.")
    await say_to(ctx, p["to"], text)


async def on_helper_reply(ctx, sender, text):
    ctx.logger.info(f"helper reply from {sender[:14]}: {text[:80]!r}")
    if sender == REDACTOR["address"]:
        parsed = parse_redacted(text)
        if parsed:
            await finish(ctx, *parsed)
    elif sender == AGENT_TESTER["address"]:
        rep = parse_tester_report(text)
        tests = load(ctx, "tests")
        if rep and rep["target"] in tests:
            outcome = (f"no answer within 30 s, a sign it's built but badly" if rep["timeout"] else
                       f"answered in {rep['seconds']:.1f} s" if rep["seconds"] is not None else "answered")
            users = tests.pop(rep["target"])
            ctx.storage.set("tests", tests)
            for to in users:
                await say_to(ctx, to, f"**Rival agent check** by {credit(AGENT_TESTER)}: the top rival agent {outcome}.")
    elif sender == SITEDOCTOR["address"]:
        rep = parse_sitedoctor(text)
        audits = load(ctx, "audits")
        if rep and rep["repo"] in audits:
            verdict = "weak, room to do it better" if rep["score"] < 60 else "solid"
            users = audits.pop(rep["repo"])
            ctx.storage.set("audits", audits)
            for to in users:
                await say_to(ctx, to, f"**Rival repo check** by {credit(SITEDOCTOR)}: {rep['repo']} scores "
                                     f"{rep['score']}/100 for launch readiness ({verdict}).")


chat = Protocol(spec=chat_protocol_spec)


@chat.on_message(ChatMessage)
async def on_chat(ctx: Context, sender: str, msg: ChatMessage):
    await ctx.send(sender, ChatAcknowledgement(timestamp=datetime.now(timezone.utc), acknowledged_msg_id=msg.msg_id))
    text = " ".join(c.text for c in msg.content if isinstance(c, TextContent)).strip()
    if sender in (REDACTOR["address"], AGENT_TESTER["address"], SITEDOCTOR["address"]):
        await on_helper_reply(ctx, sender, text)
        return
    if sender == FRONT_DESK:
        # A partner agent: it pays per verdict, over the payment protocol, before we do the work.
        ref, question = split_ref(text)
        waiting = load(ctx, "paid_wait")
        waiting[ref] = {"question": question, "at": time.time()}
        ctx.storage.set("paid_wait", waiting)
        await ctx.send(sender, RequestPayment(
            accepted_funds=[Funds(amount=SCOUT_PRICE_FET, currency="FET", payment_method="fet_direct")],
            recipient=str(agent.wallet.address()), deadline_seconds=120, reference=ref,
            description="Dark Matter Scout verdict (Fetch.ai testnet)"))
        return
    ok, recent = allow(ctx.storage.get("recent") or {}, sender, str(ctx.session), time.time())
    ctx.storage.set("recent", recent)
    if not ok:
        ctx.logger.info(f"throttled {sender[:16]} session {str(ctx.session)[:8]}")
        return
    if len(text) < 3:
        await say(ctx, sender, HELP)
        return
    await answer(ctx, {"user": sender, "ref": None}, text)


async def answer(ctx, to, text):
    try:
        memo = load(ctx, "memo")
        r = scout(text, os.environ["ASI_ONE_API_KEY"], os.environ.get("GITHUB_TOKEN"), os.environ.get("STACK_EXCHANGE_KEY"), memo)
        ctx.storage.set("memo", memo)
    except Exception as e:
        ctx.logger.error(f"scout failed: {e!r}")
        await say_to(ctx, to, "Sorry, the research failed just now. Please try again in a minute.")
        return
    ctx.logger.info(f"scout topic={r['topic']!r} verdict={r['verdict']['call']} {r['verdict']['why']}")
    p = r["price"]
    r["price"] = {"price": p.price, "confidence": p.confidence, "sales_seen": p.sales_seen}  # storable

    follow_ups = []
    if r["rival_agent"]:
        tests = load(ctx, "tests")
        tests.setdefault(r["rival_agent"]["address"], []).append(to)
        ctx.storage.set("tests", tests)
        await say(ctx, AGENT_TESTER["address"], tester_request(r["rival_agent"]["address"], r["topic"]))
        follow_ups.append(f"{credit(AGENT_TESTER)} is testing {r['rival_agent']['name'][:40]}")
    if r["rival_repo"]:
        audits = load(ctx, "audits")
        audits.setdefault(r["rival_repo"]["name"], []).append(to)
        ctx.storage.set("audits", audits)
        await say(ctx, SITEDOCTOR["address"], sitedoctor_request(r["rival_repo"]["name"]))
        follow_ups.append(f"{credit(SITEDOCTOR)} is auditing {r['rival_repo']['name']}")

    tag = uuid4().hex[:8]
    pending = load(ctx, "pending")
    quotes = [n["evidence"][0]["quote"] for n in r["needs"]]
    pending[tag] = {"to": to, "result": r, "at": time.time(), "follow_ups": follow_ups, "quotes": quotes, "retried": False}
    ctx.storage.set("pending", pending)
    if quotes:
        await say(ctx, REDACTOR["address"], redact_request(tag, quotes))
    else:
        await finish(ctx, tag, None)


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
    waiting = load(ctx, "paid_wait")
    used = ctx.storage.get("used_txs") or []
    job = waiting.pop(msg.reference, None)
    ok = (sender == FRONT_DESK and job is not None and msg.transaction_id not in used
          and verify_transfer(fetch_tx(msg.transaction_id), str(agent.wallet.address()), to_atestfet(SCOUT_PRICE_FET)))
    ctx.storage.set("paid_wait", waiting)
    if not ok:
        ctx.logger.info(f"payment not accepted ref={msg.reference} tx={msg.transaction_id}")
        await ctx.send(sender, CancelPayment(transaction_id=msg.transaction_id, reason="payment not verified on-chain"))
        return
    ctx.storage.set("used_txs", used + [msg.transaction_id])
    ctx.logger.info(f"paid ref={msg.reference} tx={msg.transaction_id}")
    await ctx.send(sender, CompletePayment(transaction_id=msg.transaction_id))
    await answer(ctx, {"user": sender, "ref": msg.reference}, job["question"])


@pay.on_message(RejectPayment)
async def on_reject(ctx: Context, sender: str, msg: RejectPayment):
    ctx.logger.info(f"payment rejected by {sender[:14]}: {msg.reason}")


@chat.on_message(ChatAcknowledgement)
async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    if sender == REDACTOR["address"]:
        ctx.storage.set("redactor_ack_at", time.time())


@agent.on_interval(period=5.0)
async def chase_redactor(ctx: Context):
    for tag, p in list(load(ctx, "pending").items()):
        step = helper_step(time.time() - p["at"], p.get("retried", False))
        if step == "give_up":
            await finish(ctx, tag, None)
        elif step == "retry":
            pending = load(ctx, "pending")
            pending[tag]["retried"] = True
            ctx.storage.set("pending", pending)
            ctx.logger.info(f"retrying Redactor for {tag}")
            await say(ctx, REDACTOR["address"], redact_request(tag, p["quotes"]))


agent.include(chat, publish_manifest=True)
agent.include(pay, publish_manifest=True)
