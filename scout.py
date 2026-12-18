"""Scout core: is an idea worth building, and why hasn't anyone done it? Pure functions, no I/O.

The verdict is the best explanation for why the gap exists (PLAN.md's table). "High" and "low" are
relative to every idea scored in the same run, never a number chosen in advance.
"""

import math
import re
from statistics import median

from gaps import signal

SUPPLY_MEASURES = ("github_repos", "agentverse_interactions", "apify_users_30d", "app_ratings")

VERDICTS = {
    # (demand high, supply high, many complaints about existing tools) -> verdict
    (True, False, False): ("GO", "Nobody has built it", "Build the basic version: the demand is there and nothing serves it."),
    (True, False, True): ("GO", "Nobody has built it", "Build the basic version: the demand is there and nothing serves it."),
    (True, True, True): ("GO", "Built, but badly", "Compete on the flaw people name in the complaints."),
    (True, True, False): ("NO-GO", "Already solved", "People want it, and the existing tools seem to satisfy them."),
    (False, True, True): ("NO-GO", "Already solved", "Plenty of tools and little demand; the complaints are about a small market."),
    (False, True, False): ("NO-GO", "Already solved", "Plenty of tools and little demand."),
    (False, False, True): ("NO-GO", "No real need (yet)", "Little demand and little supply: nobody is asking yet."),
    (False, False, False): ("NO-GO", "No real need (yet)", "Little demand and little supply: nobody is asking yet."),
}
# "Many" complaints: at least this many checked quotes naming an existing tool.
MANY_COMPLAINTS = 2
# Demand is compared across ideas, so it counts only sources every idea is searched on. The forums
# rate-limit parallel searches, so they feed the main idea's quotes but not the comparison.
DEMAND_SOURCES = {"Hacker News", "GitHub", "Stack Overflow"}


def verdict(demand_high, supply_high, complaints):
    call, why, advice = VERDICTS[(demand_high, supply_high, complaints >= MANY_COMPLAINTS)]
    return {"call": call, "why": why, "advice": advice}


def relative_highs(values):
    mid = median(values)
    return [v > mid for v in values]


def demand_index(posts):
    return sum(signal(p["text"]) for p in posts if p["source"] in DEMAND_SOURCES)


def _idea_words(s):
    return {w.rstrip("s") for w in re.findall(r"[a-z]{3,}", s.lower())}


def relevant(tool_text, topic):
    """Does a search hit actually serve this idea? Store searches match loosely, so require shared words."""
    want = _idea_words(topic)
    return len(want & _idea_words(tool_text)) >= min(2, len(want))


def supply_index(supply, measures=SUPPLY_MEASURES):
    # Logs so one enormous count (GitHub has repos for everything) can't swamp the other measures.
    return sum(math.log10(1 + supply[m]) for m in measures) / len(measures)


def shared_measures(supplies):
    """The supply measures every idea got, so a source that was down for one idea can't make it look unserved."""
    shared = [m for m in SUPPLY_MEASURES if all(m in s for s in supplies)]
    if not shared:
        raise ValueError("no supply source answered for every idea")
    return shared


def _brand(name, topic_words):
    """The distinctive first word of a tool's name, or None if it's a generic word from the topic."""
    words = re.findall(r"[a-z0-9]{4,}", name.lower().split("/")[-1])
    return words[0] if words and words[0] not in topic_words else None


def tool_complaints(findings, tool_names, topic=""):
    """How many checked quotes name an existing tool: the "built, but badly" evidence."""
    topic_words = set(re.findall(r"[a-z0-9]{4,}", topic.lower()))
    brands = {b for b in (_brand(n, topic_words) for n in tool_names) if b}
    return sum(1 for f in findings
               if any(re.search(rf"\b{re.escape(b)}", (f["quote"] + " " + f["workaround"]).lower()) for b in brands))
