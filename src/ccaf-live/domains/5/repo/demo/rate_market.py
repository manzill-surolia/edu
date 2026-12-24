"""
A question about the rates of other banks, the trouble of that day, and a scripted Claude for every role of the team.

It answers from the tools' results in the request, so what it knows depends on what the code has passed on. It makes one
slip on purpose: its first query for the bonus has an operator, although the tool's description says that none is known.
"""

from __future__ import annotations

import itertools
import json
import re

from backend import bank, customers, market
from claude_env import reply, text, tool_use

QUESTIONS = {
    "savings": "What do other banks pay on a savings account? We pay 2.1%.",
    "bonus": "Do other banks pay new customers a bonus?",
    "loans": "What do loans over 60 months cost at other banks? The market study MS-26 is in the library.",
    "credit_unions": "What do credit unions pay on savings? The register has a table \"credit unions\".",
}


def set_up() -> None:
    """The bank a day after the morning at the support desk (5.2). Three cases wait for a person, one of them about a rate."""
    bank.reset()
    for _ in range(3):
        bank.next_day()
    customers.reset()
    for why in ("asked for a person", "not decided by the rules: the rate of Hillcrest Bank", "no progress"):
        customers.hand_over({"why": why})
    market.reset()
    market.TROUBLE["portal"] = [503]
    market.TROUBLE["slow"] = {("MS-26", "4")}


def results(messages: list[dict]) -> list[tuple[bool, object]]:
    """The newest tool results: did the call work, and its data."""
    blocks = messages[-1]["content"]
    return [] if isinstance(blocks, str) else [(not b["is_error"], json.loads(b["content"][0]["text"])) for b in blocks]


def calls(messages: list[dict], name: str, *inputs: dict) -> object:
    return reply("tool_use", *(tool_use(f"t{len(messages)}-{n}", name, args) for n, args in enumerate(inputs)))


def says(words: str) -> object:
    return reply("end_turn", text(words))


# ---------------------------------------------------------------------------
# The subagents
# ---------------------------------------------------------------------------
def searcher(messages: list[dict]) -> object:
    got = results(messages)
    if not got:
        savings = "savings account" in messages[0]["content"]
        return calls(messages, "search_rates", {"query": "savings account" if savings else "new customer bonus > $50"})
    worked, data = got[-1]
    if not worked and data.get("category") == "validation":
        return calls(messages, "search_rates", {"query": re.sub(r" [^\w ].*", "", data["attempted"]["query"])})
    offers = data if isinstance(data, list) else data.get("results", [])  # the old code wraps them
    if not worked or not offers:
        return says("The portal gave no answer." if not worked else "The portal has no such offer.")
    return says(f"Other banks pay {', '.join('{rate}% ({bank})'.format(**offer) for offer in offers)}.")


def reader(messages: list[dict]) -> object:
    got = results(messages)
    if not got:
        chapters = re.findall(r"\b\d\b", messages[0]["content"].partition("Task: ")[2]) or ["all"]
        return calls(messages, "read_document", *({"document": "MS-26", "chapter": chapter} for chapter in chapters))
    texts = [data["text"] for worked, data in got if worked]
    return says(" ".join(f"{line.partition(':')[0]}: median {re.search(r'median is (.+%)', line)[1]} a year." for line in texts)
                or "The study is too long for one request.")


def register_reader(messages: list[dict]) -> object:
    return says("The register gave no answer.") if results(messages) else calls(messages, "read_register", {"table": "credit unions"})


# ---------------------------------------------------------------------------
# The coordinator and the synthesis
# ---------------------------------------------------------------------------
FIRST = [("rate-search", "savings", "Find the offers for a savings account."), ("rate-search", "bonus", "Look for a bonus above $50 for new customers."),
         ("document-analysis", "loans", "Find the usual cost of loans in MS-26."), ("register-reader", "credit_unions", "Read the table credit unions.")]


def coordinator(messages: list[dict]) -> object:
    """Starts everything at once, and splits a text that is too long into the chapters about loans."""
    got = results(messages)
    if not got:
        return calls(messages, "start_subagent", *(dict(zip(("subagent", "area", "task"), first)) for first in FIRST))
    for _, area in got:
        for error in area["errors"]:
            if error["category"] == "context_exceeded":
                chapters = re.findall(r"(\d) [\w ]*loans", error["alternatives"])
                return calls(messages, "start_subagent", {"subagent": "document-analysis", "area": area["area"],
                                                          "task": f"Read chapters {', '.join(chapters)} of MS-26, each on its own."})
    return says("Everything that can be found out now is there.")


def synthesis(message: str) -> object:
    """One text for each area with findings. It names a chapter that is missing."""
    texts = {}
    for area in json.loads(message):
        if area["findings"]:
            # re.findall() finds each chapter named in the area's gaps, and the text says that it is missing.
            missing = [f"Without {chapter}." for chapter in re.findall(r"chapter \d", str(area["gaps"]))]
            texts[area["area"]] = " ".join(area["findings"] + missing)
    return says(json.dumps(texts))


def old_synthesis(message: str) -> object:
    lines = []
    for area, found in json.loads(message).items():
        offers = ", ".join("{bank} {rate}%".format(**offer) for offer in found)
        lines.append(f"{area}: {offers}." if found else f"{area}: there are no such offers.")
    return says("\n".join(lines))


def team(**request) -> object:
    """Plays every role. The system prompt says which one."""
    from errors import coverage, market_report, old_report, subagents  # here, because they are the programs that use this file

    system, messages = request["system"], request["messages"]
    if system == market_report.COORDINATOR:
        return coordinator(messages)
    if system == coverage.SYNTHESIS:
        return synthesis(messages[0]["content"])
    if system == old_report.OLD_SYNTHESIS:
        return old_synthesis(messages[0]["content"])
    role = next(who for who, subagent in subagents.TEAM.items() if subagent.system == system)
    return {"rate-search": searcher, "document-analysis": reader, "register-reader": register_reader}[role](messages)


SCRIPT = itertools.repeat(team)
