"""Gap Finder I/O: fetch posts from every source, have the AI read them, return ranked needs.

Cost per call: 9 HTTP searches (HN, GitHub, Stack Overflow, 6 forums) + 1 ASI:One completion.
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import requests

from gaps import extraction_prompt, parse_extractions, rank, verify
from sources import (DISCOURSE_HOSTS, discourse_url, github_url, hn_url, parse_discourse, parse_github,
                     parse_hn, parse_stackexchange, stackexchange_url)

ASI_URL = "https://api.asi1.ai/v1/chat/completions"
UA = {"User-Agent": "dark-matter-gap-finder"}
POSTS_PER_SOURCE = 6  # Keeps the AI prompt small enough to answer in seconds.


def _get(url, headers=None):
    r = requests.get(url, timeout=15, headers={**UA, **(headers or {})})
    r.raise_for_status()
    return r.json()


def fetch_posts(topic, github_token=None, stackexchange_key=None, forums=True, per_source=POSTS_PER_SOURCE):
    """All sources in parallel. A source that fails is reported in `failed`, not silently dropped."""
    gh_headers = {"Authorization": f"Bearer {github_token}"} if github_token else None
    jobs = {
        "Hacker News": lambda: parse_hn(_get(hn_url(topic))),
        "GitHub": lambda: parse_github(_get(github_url(topic), gh_headers)),
        "Stack Overflow": lambda: parse_stackexchange(_get(stackexchange_url(topic, stackexchange_key))),
        **({h: (lambda h=h: parse_discourse(_get(discourse_url(h, topic)), h)) for h in DISCOURSE_HOSTS} if forums else {}),
    }
    posts, failed = [], []
    with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        futures = {name: pool.submit(job) for name, job in jobs.items()}
        for name, fut in futures.items():
            try:
                posts += [p for p in fut.result() if len(p["text"]) > 40][:per_source]
            except Exception as e:
                failed.append(f"{name}: {e.__class__.__name__}")
    return posts, failed


def cap_per_source(posts, n=POSTS_PER_SOURCE):
    """First n posts from each source, so the AI prompt stays small."""
    seen = {}
    return [p for p in posts if seen.setdefault(p["source"], 0) < n and not seen.update({p["source"]: seen[p["source"]] + 1})]


def read_posts(topic, posts, asi_key):
    """One ASI:One completion over all posts at once."""
    r = requests.post(ASI_URL, timeout=90, headers={**UA, "Authorization": f"Bearer {asi_key}"},
                      json={"model": "asi1-mini", "temperature": 0,
                            "messages": [{"role": "user", "content": extraction_prompt(topic, posts)}]})
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]


def find_gaps(topic, asi_key, github_token=None, stackexchange_key=None):
    posts, failed = fetch_posts(topic, github_token, stackexchange_key)
    items = parse_extractions(read_posts(topic, posts, asi_key)) if posts else []
    found = verify(items, posts)
    return {"topic": topic, "posts_read": len(posts), "proposed": len(items), "verified": len(found),
            "failed_sources": failed, "needs": rank(found, datetime.now(timezone.utc))}


def search_terms(text, asi_key):
    """Short search query from a chat message; one ASI:One completion when the message is long."""
    if len(text.split()) <= 5:
        return text.strip(" ?.!")
    r = requests.post(ASI_URL, timeout=30, headers={**UA, "Authorization": f"Bearer {asi_key}"},
                      json={"model": "asi1-mini", "temperature": 0, "messages": [{"role": "user", "content":
                            "Give a 2-4 word search query for the product area in this message. "
                            f"Answer with the query only.\n\n{text}"}]})
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"].strip().strip('"').strip()[:60]
