"""The creations we bought on the marketplace, and how to talk to them. Pure: message formats only.

Each is another builder's agent, reached over the Fetch.ai chat protocol. Credited by name in
every answer that uses it.
"""

import re

REDACTOR = {"address": "agent1qwuf27h33dhkepuk7t4hzanzjl68tjvxzphpx3hpgh2fuhgggapc2zq0hx2",
            "name": "Need-to-Know Redactor", "creator": "nianniaw"}
AGENT_TESTER = {"address": "agent1qwqmmey99dheykwqn8tzzv7jawu6yyf57e5fn0lg80ywg4jxugu8c3nkacc",
                "name": "Agent Tester", "creator": "dbakhru"}
SITEDOCTOR = {"address": "agent1qt20ajgyg20cqsd4nkcr0jy0ux4kyygqkq9j7q9elvlqs3jx6ph35k9ccd8",
              "name": "SiteDoctor", "creator": "clai74"}


def redact_request(tag, quotes):
    """One message carrying every quote, numbered so the cleaned text maps back. The tag finds the request."""
    lines = [f"req {tag}"] + [f"[[{i}]] " + re.sub(r"\s+", " ", q) for i, q in enumerate(quotes, 1)]
    return "\n".join(lines)


def parse_redacted(text):
    """(tag, quotes) from the Redactor's reply, or None if this isn't one."""
    tag = re.search(r"^req (\S+)$", text, re.M)
    parts = re.findall(r"\[\[(\d+)\]\] (.*)", text)
    if not tag or not parts:
        return None
    return tag.group(1), [q.strip() for _, q in sorted(parts, key=lambda p: int(p[0]))]


def tester_request(address, prompt):
    return f"test {address} : {prompt}"


def parse_tester_report(text):
    if "TEST REPORT" not in text:
        return None
    target = re.search(r"Target:\s*(agent1\w+)", text)
    seconds = re.search(r"Response time:\s*([\d.]+)\s*s", text)
    return {"target": target.group(1) if target else None,
            "seconds": float(seconds.group(1)) if seconds else None,
            "timeout": "TIMEOUT" in text.upper()}


def sitedoctor_request(repo):
    return f"Audit github.com/{repo}"


def parse_sitedoctor(text):
    score = re.search(r"Readiness Score:\s*(\d+)\s*/\s*100", text)
    repo = re.search(r"Repo Audit\s*[—-]\s*`([\w.-]+/[\w.-]+)`", text)
    if not score or not repo:
        return None
    return {"repo": repo.group(1), "score": int(score.group(1))}
