"""Where complaints come from: search URLs and parsers for each source. Pure; the caller does the fetching.

Every parser returns posts shaped {source, url, title, text, created_at}.
All sources were checked from a hosted Agentverse agent at 12:20 on the day.
"""

import html
import re
from datetime import datetime, timezone
from urllib.parse import quote

# Developer forums running Discourse, which share one search API.
DISCOURSE_HOSTS = [
    "community.openai.com",
    "discuss.huggingface.co",
    "forum.cursor.com",
    "community.n8n.io",
    "community.make.com",
    "forum.langchain.com",
]


def strip_html(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def hn_url(topic):
    return f"https://hn.algolia.com/api/v1/search?query={quote(topic)}&tags=(story,comment)&hitsPerPage=20"


def parse_hn(data):
    posts = []
    for h in data.get("hits", []):
        text = strip_html(h.get("comment_text") or h.get("story_text") or h.get("title") or "")
        posts.append({"source": "Hacker News", "url": f"https://news.ycombinator.com/item?id={h['objectID']}",
                      "title": h.get("title") or h.get("story_title") or "", "text": text,
                      "created_at": h.get("created_at", "")})
    return posts


def github_url(topic):
    return f"https://api.github.com/search/issues?q={quote(topic)}+is%3Aissue&sort=reactions&per_page=15"


def parse_github(data):
    return [{"source": "GitHub", "url": i["html_url"], "title": i["title"],
             "text": i["title"] + (". " + strip_html(i["body"])[:1500] if i.get("body") else ""),
             "created_at": i.get("created_at", "")}
            for i in data.get("items", [])]


def stackexchange_url(topic, key=None):
    url = (f"https://api.stackexchange.com/2.3/search/advanced?q={quote(topic)}&site=stackoverflow"
           f"&pagesize=15&sort=relevance&filter=withbody")
    return url + (f"&key={key}" if key else "")


def parse_stackexchange(data):
    return [{"source": "Stack Overflow", "url": i["link"], "title": html.unescape(i["title"]),
             "text": f"{html.unescape(i['title'])}. {strip_html(i.get('body', ''))[:1500]}",
             "created_at": datetime.fromtimestamp(i["creation_date"], timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
            for i in data.get("items", [])]


def discourse_url(host, topic):
    return f"https://{host}/search.json?q={quote(topic)}"


def parse_discourse(data, host):
    topics = {t["id"]: t for t in data.get("topics", [])}
    posts = []
    for p in data.get("posts", [])[:10]:
        t = topics.get(p["topic_id"], {"title": "", "slug": "topic"})
        posts.append({"source": host, "url": f"https://{host}/t/{t['slug']}/{p['topic_id']}", "title": t["title"],
                      "text": f"{t['title']}. {strip_html(p.get('blurb', ''))}", "created_at": p.get("created_at", "")})
    return posts
