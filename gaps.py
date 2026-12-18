"""Gap Finder core: turn posts into ranked, quote-checked unmet needs. Pure functions, no I/O.

The AI reads posts in a fixed format; anything outside the format is thrown out, and a
quote survives only if it appears word for word in its post. Ranking is a rule, not the AI.
"""

import json
import re
from datetime import datetime

FIELDS = ("post", "need", "who", "workaround", "pays", "quote")

# Strength of demand a phrase signals: paying beats searching beats grumbling.
SIGNALS = [
    (3, r"\b(would|i'?d|happy to|willing to|gladly) pay\b|take my money|shut up and take|pay for (a|this|that|it)\b"),
    (2, r"\bstill no\b|\bno good (way|tool|solution)|is there (a|any) (tool|way|app|service)|wish (there was|someone|i had)"
        r"|looking for a (tool|way|solution)|does anyone know (a|of)|why is there no|can'?t find (a|any)"),
    (1, r"frustrat|annoying|\bpain\b|painful|\bhate\b|broken|doesn'?t work|nightmare|tedious|by hand|manually"),
]
HALF_LIFE_DAYS = 180
# Two need labels are the same need when this share of their meaningful words overlap.
SAME_NEED = 0.34
FILLER = {"the", "and", "for", "per", "with", "without", "via", "from", "into", "that", "your", "their", "tool", "way"}


def signal(text):
    return max((w for w, pat in SIGNALS if re.search(pat, text, re.I)), default=0)


def extraction_prompt(topic, posts):
    numbered = "\n\n".join(f"[{i}] ({p['source']}) {p['text'][:1200]}" for i, p in enumerate(posts))
    return (
        f"Topic: {topic}\n\nBelow are numbered posts. Find every post where someone expresses an unmet need "
        f"related to the topic: a problem they have, a tool they want, or a complaint about an existing tool.\n"
        f"Answer with a JSON array only, no prose. One object per need, with exactly these keys:\n"
        f'  "post": the post number,\n'
        f'  "need": the need in at most 8 words (use the same wording for posts with the same need),\n'
        f'  "who": who has the need,\n'
        f'  "workaround": what they do now, or "unknown",\n'
        f'  "pays": true if they say or clearly imply they would pay, else false,\n'
        f'  "quote": one sentence copied EXACTLY, character for character, from the post that shows the need.\n'
        f"Skip posts with no real need. If none, answer [].\n\n{numbered}"
    )


def parse_extractions(text):
    m = re.search(r"\[.*\]", text, re.S)
    if not m:
        return []
    try:
        items = json.loads(m.group(0))
    except json.JSONDecodeError:
        return []
    return [i for i in items if isinstance(i, dict) and all(k in i for k in FIELDS) and isinstance(i["post"], int)]


def _norm(s):
    return re.sub(r"\s+", " ", s).strip().lower()


def verify(items, posts):
    """Keep only items whose quote appears word for word in the post they cite."""
    kept = []
    for i in items:
        if not 0 <= i["post"] < len(posts):
            continue
        p = posts[i["post"]]
        q = _norm(str(i["quote"])).rstrip(".")
        if len(q) >= 12 and q in _norm(p["text"]):
            kept.append({**{k: i[k] for k in FIELDS if k != "post"},
                         "url": p["url"], "source": p["source"], "created_at": p["created_at"]})
    return kept


def _words(s):
    return {w.rstrip("s") for w in re.findall(r"[a-z]{3,}", s.lower())} - FILLER


def _age_days(created_at, now):
    try:
        t = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
    except ValueError:
        return HALF_LIFE_DAYS  # Unknown age counts as moderately old rather than fresh.
    return max(0.0, (now - t).total_seconds() / 86400)


def rank(findings, now, top=5):
    """Group findings by need and score each group: frequency x signal strength x recency."""
    groups = []
    for f in findings:
        w = _words(f["need"])
        home = next((g for g in groups if len(w & g["words"]) / max(1, len(w | g["words"])) >= SAME_NEED), None)
        if home is None:
            home = {"need": f["need"], "words": w, "findings": []}
            groups.append(home)
        home["findings"].append(f)

    ranked = []
    for g in groups:
        fs = g["findings"]
        # Strength comes from the checked quote's own words, not the AI's unverifiable "pays" flag.
        strength = max(signal(f["quote"]) for f in fs)
        recency = sum(0.5 ** (_age_days(f["created_at"], now) / HALF_LIFE_DAYS) for f in fs) / len(fs)
        ranked.append({
            "need": g["need"],
            "count": len(fs),
            "strength": strength,
            "score": round(len(fs) * (1 + strength) * recency, 2),
            "pays": sum(1 for f in fs if signal(f["quote"]) == 3),
            "evidence": sorted(fs, key=lambda f: signal(f["quote"]), reverse=True)[:3],
        })
    return sorted(ranked, key=lambda g: g["score"], reverse=True)[:top]
