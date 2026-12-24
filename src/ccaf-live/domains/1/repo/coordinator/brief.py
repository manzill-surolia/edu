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


def write_brief(case: Case, subagent: str, question: str) -> str:
    """The one message a subagent starts with."""
    if others := [c for c in claims_in(question) if c != case.claim_id]:
        raise ValueError(f"the question names {', '.join(others)}. Ask about {case.claim_id} only.")
    # Step 3: Keep a controlled information flow: build each subagent's brief from this claim only.
    #
    #   The coordinator's history runs on all day, from claim to claim. Sent to a subagent, it would carry the storm incidents found for CL-303 into the rating of CL-301, a burst pipe, as it did at the old desk. A subagent should get what its job needs, and nothing it could mistake for evidence.
    #
    #   Good practice: build each subagent's brief in code from the current task's facts only, because Claude treats whatever is in its context as possible evidence.
    #   Bad practice: forwarding the coordinator's whole history: facts from earlier tasks ride along, and a subagent may rate this task on another one's evidence.
    #
    #   So code, not the coordinator, writes the brief: the claim, the coordinator's question and, for synthesis, what was found about this claim. write_brief(case, subagent, question) builds it; a question naming another claim was refused just above.
    # The claim's own file and the question are always in it; the coordinator's history never is.
    parts = [f"Claim {case.claim_id}:\n{json.dumps(case.claim)}", f"Your question: {question}"]
    # synthesis also gets part_of(case, name) for each research subagent: what it found, that it failed, or that it never started.
    if subagent == "synthesis":
        parts += [part_of(case, name) for name in ("incident-search", "policy-analysis")]
    # The parts become the one message that the subagent starts with.
    return "\n\n".join(parts)


def part_of(case: Case, name: str) -> str:
    """One research subagent's part of the brief. Found, failed and not started must not look the same."""
    lines = [f"{name} found:", *case.findings[name]] if name in case.findings else []
    if error := case.failures.get(name):
        lines.append(f"{name}: FAILED, {error['description']}. What it would have found is unknown.")
        lines += [f"It had found: {json.dumps(part)}" for part in error["partial_results"]]
    return "\n".join(lines) or f"{name}: not started. The claim was judged {case.kind}."


def made_from(case: Case) -> str:
    # Step 7: Show incomplete coverage: write into the report, by code, what it was made from.
    #
    #   If the coordinator splits the work too narrowly, part of the question gets no subagent at all. That overly narrow task decomposition leads to incomplete coverage nobody sees: a report rated without the incident search looks just like one whose search found nothing. CL-301 is routine, so it gets no search, and the search for CL-305 failed; a reader of either report must see that.
    #
    #   Good practice: stamp each report in code with what it was built from and what failed or was skipped, instead of trusting the model to mention what it never received.
    #   Bad practice: leaving coverage unstated: a report made without a search looks just like one whose search found nothing, and the reader trusts it.
    #
    #   So code, not synthesis, notes what each report was made from, and names what is missing and why: made_from(case) writes the note, and subagent_tool(case, name, args) files it with the report.
    # The two research subagents, and the word each adds to the note when it found something.
    names = {"policy-analysis": "policy", "incident-search": "incidents"}
    # have names the parts whose findings are in the case, such as "policy and incidents".
    have = " and ".join(word for name, word in names.items() if name in case.findings)
    # A note with one part only says "only", so "policy only" can't be read as the whole picture.
    text = f"{have or 'no findings'}{' only' if have in names.values() else ''}"
    # A subagent that failed is named: "policy only (incident-search failed)".
    if failed := [name for name in names if name in case.failures]:
        return f"{text} ({' and '.join(failed)} failed)"
    # With no search, the note says why, from the coordinator's judgement: "(routine claim, no search)".
    return text if "incident-search" in case.findings else f"{text} ({case.kind} claim, no search)"
