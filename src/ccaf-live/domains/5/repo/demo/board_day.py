"""
The board's four questions, and a scripted Claude that reads the papers and writes the report.

It works only with what stands in its request. It makes two slips on purpose: it shortens a quote, and in its first draft it
writes the average of two figures that don't agree.
"""

from __future__ import annotations

import itertools
import json
import re

from backend import bank, market
from claude_env import reply, text

QUESTIONS = {
    "savings_rate": "What does a savings account in the state pay on average, in percent a year?",
    "loan_cost": "What does a personal loan over 60 months cost, in percent a year?",
    "phone_share": "How many percent of bank customers do most of their banking on a phone?",
    "credit_unions": "What do credit unions pay on savings, in percent a year?",
}
ANSWERS = {  # how a paper answers each question
    "savings_rate": r"[^.]*average savings account.*?([\d.]+)% a year.*?\.(?= |$)",
    "loan_cost": r"A personal loan.*?median (?:is|cost of) ([\d.]+)%.*?\.(?= |$)",
    "phone_share": r"([\d.]+)% of bank customers do most of their banking on a phone\.",
    "credit_unions": r'"name": "[^"]+", "savings_rate": ([\d.]+)',
}
MONTHS = "January February March April May June July August September October November December".split()


def set_up() -> None:
    """The day after the report of errors/. The portal works again. Our key still can't read the credit unions."""
    bank.reset()
    for _ in range(4):
        bank.next_day()
    market.reset()


def says(answer: dict) -> object:
    return reply("end_turn", text(json.dumps(answer)))


def read(paper: str) -> list[dict]:
    """What a paper says about each question, when its data are from, and from whom it has them."""
    dates = re.findall(rf"({'|'.join(MONTHS)})(?: \d+,)? (\d{{4}})", paper)
    counted, repeats = re.search(r"[^.]*\d (?:banks|customers) .*?\.(?= |$)", paper), re.search(r"says the ([A-Z][\w ]+)\.", paper)
    return [{"claim": found[0].strip(" .") + (f" ({' '.join(dates[-1])})" if dates else ""), "quote": found[0].strip(),
             "method": counted[0].strip() if counted else "The paper doesn't say.", "repeats": repeats[1] if repeats else None,
             "measured": f"{dates[-1][1]}-{MONTHS.index(dates[-1][0]) + 1:02d}" if dates else None, "value": float(found[1]), "question": question}
            for question, pattern in ANSWERS.items() if (found := re.search(pattern, paper))]


def reader(message: str) -> object:
    findings = read(message.partition("PAPER: ")[2].partition("\n")[2].partition("\n\nYour last answer")[0])
    if "MS-26" in message and "not accepted" not in message:
        findings[0]["quote"] = "A personal loan over 60 months costs 8.1% a year."  # shorter, and no longer the paper's words
    return says({"findings": findings})


def old_reader(message: str) -> object:
    findings = read(message.partition("\n\n")[2])
    return says({"findings": [{field: f[field] for field in ("claim", "value", "question")} for f in findings]})


def values(findings: list[dict], question: str) -> list[float]:
    return [f["value"] for f in findings if f["question"] == question]


def old_synthesis(message: str) -> object:
    """The only thing it can do with three numbers that differ: put them together."""
    findings = json.loads(message)
    rates, loans, phones = (values(findings, question) for question in ("savings_rate", "loan_cost", "phone_share"))
    average = round(sum(rates) / len(rates), 1)
    return says({"text": f"Savings accounts pay {average}% on average. Personal loans cost {loans[0]}%. {phones[-1]:g}% of bank customers do most "
                         f"of their banking on a phone, up from {phones[0]:g}% in 2021.",
                 "figures": [{"value": v, "question": q} for q, vs in (("savings_rate", [average]), ("loan_cost", loans[:1]), ("phone_share", phones)) for v in vs]})


def synthesis(message: str) -> object:
    """One entry for each question, in the part that the message names for it."""
    data = json.loads(message.partition("\n\nYour last answer")[0])
    draft = {part: [] for part in ("well_established", "contested", "changed_over_time", "one_source", "coverage_gaps")}
    for question, part in data["parts"].items():
        mine = [f for f in data["findings"] if f["question"] == question]
        entry = {"text": "What credit unions pay on savings is not known.", "findings": [f["number"] for f in mine], "question": question}
        if part == "contested":
            each = [f for f in mine if not f["repeats"]]
            high, low = (f["value"] for f in each)
            entry["text"] = f"Savings accounts pay {high}% or {low}% a year."
            if "not accepted" not in message:
                entry["text"] = f"Savings accounts pay about {(high + low) / 2}% a year."
            entry["why_they_differ"] = "The first counts offers to new customers, the second what existing accounts pay."
        elif part == "changed_over_time":
            entry["text"] = "Banking mostly by phone: " + ", ".join(f"{f['value']:g}% in {f['measured'][:4]}" for f in mine) + "."
        elif mine:
            entry["text"] = f"A personal loan over 60 months costs {mine[0]['value']:g}% a year."
        draft[part].append(entry)
    return says(draft)


def team(**request) -> object:
    """Plays every role. The system prompt says which one."""
    from provenance import old_synthesis as old, read_paper, synthesis as new  # here, because they are the programs that use this file

    roles = {read_paper.READ: reader, new.SYNTHESIS: synthesis, old.OLD_READ: old_reader, old.OLD_SYNTHESIS: old_synthesis}
    return roles[request["system"]](request["messages"][0]["content"])


SCRIPT = itertools.repeat(team)
