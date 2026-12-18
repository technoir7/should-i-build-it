"""Scout I/O: score an idea and three adjacent ones on demand and supply, read the evidence, decide.

Cost per call: about 52 HTTP requests (13 per idea x 4 ideas, in parallel), 3 ASI:One completions
(search query, adjacent ideas, reading posts) and 1 marketplace catalog fetch.
"""

import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from urllib.parse import quote

import requests

from gap_search import ASI_URL, cap_per_source, fetch_posts, read_posts, search_terms
from gaps import parse_extractions, rank, verify
from pricing import recommend
from scout import demand_index, relative_highs, relevant, shared_measures, supply_index, tool_complaints, verdict

UA = {"User-Agent": "dark-matter-scout"}
CATALOG_URL = "https://hackathons.crewbasecollective.com/api/marketplace/catalog?type=&search="


def _get(url, headers=None):
    r = requests.get(url, timeout=15, headers={**UA, **(headers or {})})
    r.raise_for_status()
    return r.json()


def adjacent_ideas(topic, asi_key):
    """Three neighbouring product areas, so "high" and "low" have something to be relative to."""
    r = requests.post(ASI_URL, timeout=30, headers={**UA, "Authorization": f"Bearer {asi_key}"},
                      json={"model": "asi1-mini", "temperature": 0, "messages": [{"role": "user", "content":
                            f"Name 3 neighbouring product areas to \"{topic}\" (same users or same job, different "
                            "angle), each as a 2-4 word search query. Answer with a JSON array of 3 strings only."}]})
    r.raise_for_status()
    m = re.search(r"\[.*\]", r.json()["choices"][0]["message"]["content"], re.S)
    ideas = [s for s in json.loads(m.group(0)) if isinstance(s, str)] if m else []
    # The model sometimes hands back the idea itself as a "neighbour"; comparing it with itself is meaningless.
    ideas = list(dict.fromkeys(s.strip() for s in ideas if s.strip().lower() != topic.strip().lower()))
    if len(ideas) < 2:
        raise ValueError("could not get adjacent ideas to compare against")
    return ideas[:3]


def _or_none(future):
    # One source down (GitHub rate-limits search) shouldn't sink the answer; the caller says what's missing.
    try:
        return future.result()
    except Exception:
        return None


def fetch_supply(topic, github_token=None):
    """Who already serves this: GitHub repos, Agentverse agents, Apify tools, App Store apps.
    A source that fails is left out of the measures and named in the returned `failed` list."""
    gh = {"Authorization": f"Bearer {github_token}"} if github_token else None
    q = quote(topic)
    with ThreadPoolExecutor(max_workers=4) as pool:
        repos = pool.submit(_get, f"https://api.github.com/search/repositories?q={q}&sort=stars&per_page=5", gh)
        agents = pool.submit(lambda: requests.post("https://agentverse.ai/v1/search/agents", timeout=15, headers=UA,
                                                   json={"search_text": topic, "limit": 10}).json())
        apify = pool.submit(_get, f"https://api.apify.com/v2/store?search={q}&limit=10")
        apps = pool.submit(_get, f"https://itunes.apple.com/search?term={q}&entity=software&limit=5")
        repos, agents, apify, apps = _or_none(repos), _or_none(agents), _or_none(apify), _or_none(apps)
    failed = [name for name, got in [("GitHub repos", repos), ("Agentverse search", agents),
                                     ("Apify store", apify), ("App Store", apps)] if got is None]
    repos, agents, apify, apps = repos or {}, agents or {}, apify or {}, apps or {}

    # Store searches match loosely ("removal" finds "background remover"); keep only real matches.
    agents = {"agents": [a for a in agents.get("agents", []) if relevant(a["name"] + " " + (a.get("description") or ""), topic)]}
    apify = {"data": {"items": [i for i in apify.get("data", {}).get("items", [])
                                if relevant(i["title"] + " " + (i.get("description") or ""), topic)]}}
    apps = {"results": [a for a in apps.get("results", []) if relevant(a["trackName"] + " " + (a.get("description") or "")[:500], topic)]}

    tools = (
        [{"kind": "GitHub repo", "name": r["full_name"], "size": r["stargazers_count"], "unit": "stars",
          "url": r["html_url"]} for r in repos.get("items", [])[:3]]
        + [{"kind": "Agentverse agent", "name": a["name"], "size": a.get("total_interactions", 0), "unit": "interactions",
            "address": a["address"], "url": f"https://agentverse.ai/agents/details/{a['address']}/profile"}
           for a in agents.get("agents", [])[:3]]
        + [{"kind": "Apify tool", "name": i["title"], "size": i.get("stats", {}).get("totalUsers30Days", 0),
            "unit": "users in 30 days", "url": f"https://apify.com/{i['username']}/{i['name']}"}
           for i in apify.get("data", {}).get("items", [])[:3]]
        + [{"kind": "App Store app", "name": a["trackName"], "size": a.get("userRatingCount", 0), "unit": "ratings",
            "url": a.get("trackViewUrl", "")} for a in apps.get("results", [])[:3]]
    )
    measures = {
        "github_repos": repos.get("total_count", 0),
        "agentverse_interactions": sum(a.get("total_interactions", 0) or 0 for a in agents.get("agents", [])),
        "apify_users_30d": sum(i.get("stats", {}).get("totalUsers30Days", 0) or 0
                               for i in apify.get("data", {}).get("items", [])),
        "app_ratings": sum(a.get("userRatingCount", 0) or 0 for a in apps.get("results", [])),
    }
    by_source = {"github_repos": "GitHub repos", "agentverse_interactions": "Agentverse search",
                 "apify_users_30d": "Apify store", "app_ratings": "App Store"}
    measures = {m: v for m, v in measures.items() if by_source[m] not in failed}
    return measures, tools, failed


# Enough posts per source for the demand count to separate ideas; the AI reads only the first few.
DEMAND_POSTS_PER_SOURCE = 20


def _score(topic, github_token, se_key, main):
    posts, failed = fetch_posts(topic, github_token, se_key, forums=main, per_source=DEMAND_POSTS_PER_SOURCE)
    measures, tools, supply_failed = fetch_supply(topic, github_token)
    return {"topic": topic, "posts": posts, "failed": failed + supply_failed, "supply_failed": supply_failed,
            "measures": measures, "tools": tools,
            "demand": demand_index(posts)}


def scout(text, asi_key, github_token=None, se_key=None, memo=None):
    """memo (a dict the caller keeps) pins the AI's choices per question, so asking twice gives the same
    comparison: the verdict is relative to the neighbours, and the AI picks slightly different ones each time."""
    memo = {} if memo is None else memo
    key = " ".join(text.lower().split())
    if "topic:" + key not in memo:
        memo["topic:" + key] = search_terms(text, asi_key)
    topic = memo["topic:" + key]
    if "adj:" + topic not in memo:
        memo["adj:" + topic] = adjacent_ideas(topic, asi_key)
    ideas = [topic] + memo["adj:" + topic]
    with ThreadPoolExecutor(max_workers=len(ideas)) as pool:
        scored = list(pool.map(lambda t: _score(t, github_token, se_key, main=(t == topic)), ideas))

    common = shared_measures([s["measures"] for s in scored])
    for s in scored:
        s["supply"] = supply_index(s["measures"], common)
    demand_high = relative_highs([s["demand"] for s in scored])
    supply_high = relative_highs([s["supply"] for s in scored])
    main = scored[0]
    to_read = cap_per_source(main["posts"])
    found = verify(parse_extractions(read_posts(topic, to_read, asi_key)), to_read) if to_read else []
    complaints = tool_complaints(found, [t["name"] for t in main["tools"]], topic)

    listings = _get(CATALOG_URL)["listings"]
    price = recommend(text, listings, datetime.now(timezone.utc))
    return {
        "topic": topic,
        "verdict": verdict(demand_high[0], supply_high[0], complaints),
        "demand_high": demand_high[0], "supply_high": supply_high[0], "tool_complaints": complaints,
        "compared": [{"topic": s["topic"], "demand": s["demand"], "supply": round(s["supply"], 2)} for s in scored],
        "measures": main["measures"], "tools": sorted(main["tools"], key=lambda t: t["size"] or 0, reverse=True)[:4],
        "needs": rank(found, datetime.now(timezone.utc), top=3), "verified": len(found),
        # The main idea's gaps, plus any supply source missing for a neighbour (it narrowed the comparison).
        "failed_sources": sorted(set(main["failed"]) | {f for s in scored for f in s["supply_failed"]}),
        "price": price,
        # The biggest rivals of each kind, for the bought agents to check up on.
        "rival_agent": next((t for t in main["tools"] if t["kind"] == "Agentverse agent"), None),
        "rival_repo": next((t for t in main["tools"] if t["kind"] == "GitHub repo"), None),
    }
