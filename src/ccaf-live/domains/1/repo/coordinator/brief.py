"""
What the desk knows about ONE claim, and the brief a subagent gets.

A Case is made new for every claim.
  - Code builds the brief from it; the coordinator's history is not sent.
  - The coordinator words only the question.
  - A question that names another claim is refused.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field


@dataclass
class Case:
    claim: dict  # the claim file: customer, policy, damage, amount, area
    kind: str = ""  # routine or unusual, as judged by the coordinator
    why: str = ""  # its reason, for the desk only: it could mention another claim, so no brief quotes it
    findings: dict[str, list[str]] = field(default_factory=dict)  # subagent -> what it sent back, in order
    failures: dict[str, dict] = field(default_factory=dict)  # subagent -> its error, until it succeeds
    started: list[str] = field(default_factory=list)  # the subagents, in order
    report: dict | None = None  # what the last run of synthesis filed

    @property
    def claim_id(self) -> str:
        return self.claim["claim_id"]


def claims_in(text: str) -> list[str]:
    """The claims a text names, each once."""
    return sorted(set(re.findall(r"\bCL-\d+\b", text)))


# We define write_brief(): it builds the one message a subagent starts with, as text (-> str), from one claim's Case and the question.
def write_brief(case: Case, subagent: str, question: str) -> str:
    # We use claims_in() to find every claim the question names and keep those that are not this case's claim_id; if there are any (`:=` names the list as it tests it), we raise a ValueError.
    if others := [c for c in claims_in(question) if c != case.claim_id]:
        raise ValueError(f"the question names {', '.join(others)}. Ask about {case.claim_id} only.")

    #   Good practice: build each subagent's brief in code from the current task's facts only, because the model treats whatever is in its context as possible evidence.

    #   Bad practice: forwarding the coordinator's whole history: facts from earlier tasks ride along, and a subagent may rate this task on another one's evidence.

    # Step 3:

    # We start the list of parts with two f-strings: the claim file as JSON text (json.dumps), and the question.
    parts = [f"Claim {case.claim_id}:\n{json.dumps(case.claim)}", f"Your question: {question}"]

    # If the subagent is synthesis, we add part_of(case, name) for each research subagent: what it found, that it failed, or that it never started.
    if subagent == "synthesis":
        parts += [part_of(case, name) for name in ("incident-search", "policy-analysis")]

    # We return the parts as one text, with "\n\n".join putting an empty line between them: the one message the subagent starts with.
    return "\n\n".join(parts)


def part_of(case: Case, name: str) -> str:
    """One research subagent's part of the brief. Found, failed and not started must not look the same."""
    lines = [f"{name} found:", *case.findings[name]] if name in case.findings else []
    if error := case.failures.get(name):
        lines.append(f"{name}: FAILED, {error['description']}. What it would have found is unknown.")
        lines += [f"It had found: {json.dumps(part)}" for part in error["partial_results"]]
    return "\n".join(lines) or f"{name}: not started. The claim was judged {case.kind}."


#   Good practice: stamp each report in code with what it was built from and what failed or was skipped, instead of trusting the model to mention what it never received.

#   Bad practice: leaving coverage unstated: a report made without a search looks just like one whose search found nothing, and the reader trusts it.

# We define made_from(): it writes, as text (-> str), what a report was built from and what failed or was skipped.
def made_from(case: Case) -> str:
    # Step 7:

    # We keep a dict from each research subagent's name to the short word the note uses for it.
    names = {"policy-analysis": "policy", "incident-search": "incidents"}

    # We join with " and " the word of every subagent whose findings are in case.findings, such as "policy and incidents".
    have = " and ".join(word for name, word in names.items() if name in case.findings)

    # An f-string writes have (or 'no findings' when it is empty) and adds " only" when it is a single word, so "policy only" can't be read as the whole picture.
    text = f"{have or 'no findings'}{' only' if have in names.values() else ''}"

    # If any subagent is in case.failures (`:=` names the list as it tests it), we return the text with them named, e.g. "policy only (incident-search failed)".
    if failed := [name for name in names if name in case.failures]:
        return f"{text} ({' and '.join(failed)} failed)"

    # Otherwise we return the text, and with no incident search (`if ... else`) we add why from case.kind, e.g. "(routine claim, no search)".
    return text if "incident-search" in case.findings else f"{text} ({case.kind} claim, no search)"
