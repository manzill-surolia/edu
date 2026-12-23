"""For coordinator/research.py and the tests: a stand-in for Claude, so the project runs without a key.

It is not Claude, and it says nothing about how well Claude decides. It plays three parts:

  the coordinator       replies in a fixed order: before() and after()
  a research subagent   searches the domains it was given and saves each sentence of the articles that it really got
  synthesis             opens every file it is told about and writes from what the files hold

In both runs the coordinator asks for one search a second time. Before the fix that search runs. After it, code says no.
"""

from __future__ import annotations

import json
import re

from claude_env import reply, text, tool_use

SESSION = "research_session_123"
CLOSED_AFTER = 2  # rounds. Then the program is closed, and a new coordinator goes on
FIRST = [("web-search", ["portfolio optimization", "risk analysis", "error correction"]),
         ("web-search", ["fraud detection", "quantum-safe cryptography", "regulatory compliance"])]
SECOND = ("document-analysis", ["regulatory compliance", "derivative pricing"])
AGAIN = ("web-search", ["error correction"])  # the first subagent has done this already
# What the coordinator tells synthesis at the end, before the fix. The case study calls it contradictory guidance.
WRONG_WORDS = "Compare the results with those on error correction. Still uncovered: fraud detection, risk analysis."


def start(*subagents: tuple[str, list[str]]):
    return reply("tool_use", *(tool_use(f"{kind}-{domains[0]}", "Agent", {
        "subagent_type": kind, "domains": domains,
        "prompt": "Find out what is known about quantum computing in finance, for a report."}) for kind, domains in subagents))


def before() -> list:
    return script(start(*FIRST), start(SECOND), start(AGAIN), reply("end_turn", text(WRONG_WORDS)))


def after() -> list:
    hybrid = ["hybrid protocols"]
    return script(start(*FIRST), start(SECOND, AGAIN), start(("web-search", hybrid), ("document-analysis", hybrid)),
                  reply("end_turn", text("Every domain is covered or was searched.")))


def script(*coordinator) -> list:
    """The replies for one client: the coordinator's in this order, the others made from what the program sent."""
    replies = iter(coordinator)

    def claude(**request):
        tools = [tool["name"] for tool in request["tools"]]
        if "Agent" in tools:
            return next(replies)
        return synthesis(request["messages"]) if "read_findings" in tools else researcher(request["messages"])
    return [claude] * 60  # more than the program needs


def results_in(message: dict) -> list[dict]:
    return [json.loads(part["content"]) for part in message["content"]]


def researcher(messages: list[dict]):
    if len(messages) == 1:
        domains = messages[0]["content"].split("Domains: ")[1].split(", ")
        thoughts = f"I have {len(domains)} domain(s). I search each one first, then go through the pages one after the other."
        return reply("tool_use", text(thoughts), *(tool_use(f"search-{d}", "search", {"domain": d}) for d in domains))
    if len(messages) == 3:
        pages = [page for result in results_in(messages[-1]) for page in result["pages"]]
        found = [{"claim": claim, "source_url": page["url"]} for page in pages for claim in sentences(page["text"])]
        thoughts = " ".join(f"{page['title']}: {page['source_type']}, {page['publication_date']}, worth keeping." for page in pages)
        if found:
            return reply("tool_use", text(thoughts), tool_use("save", "save_findings", {"findings": found}))
    asked = [block.input["domain"] for block in messages[1]["content"] if block.type == "tool_use"]
    missing = [domain for domain, result in zip(asked, results_in(messages[2])) if not result["pages"]]
    advice = f"Nothing here on {', '.join(missing)}. Ask the other kind of subagent." if missing else "Go on with the other domains."
    saved = [n for result in results_in(messages[-1]) for n in result.get("saved_ids", [])]
    key = saved[::-(-len(saved) // 4) or 1]  # four of them, spread over all pages
    return reply("end_turn", text(json.dumps({"coordinator_guidance": advice, "key_findings": key})))


def sentences(page: str) -> list[str]:
    """The sentences of the article, without the menu above it and the cookie notice below it."""
    return re.split(r"(?<=\.) ", page.split("\n\n")[1])


def synthesis(messages: list[dict]):
    if len(messages) == 1:
        files = re.findall(r'"storage_location": "([^"]+)"', messages[0]["content"])
        return reply("tool_use", *(tool_use(f"read-{n}", "read_findings", {"storage_location": f}) for n, f in enumerate(files)))
    by_domain: dict[str, list[str]] = {}
    for result in results_in(messages[-1]):
        for finding in result["findings"]:
            by_domain.setdefault(finding["domain"], []).append(finding["claim"])
    sections = [{"text": " ".join(claims[:2]), "domain": domain} for domain, claims in by_domain.items()]
    return reply("end_turn", text(json.dumps({"sections": sections})))
