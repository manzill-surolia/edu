"""
D1.2 · What the desk knows about ONE claim, and the brief it writes from that for a subagent

A Case is made new for every claim. The brief is built from it by code, and the coordinator's history is not sent. The
question is the one part the coordinator words itself, so a question that names another claim is refused.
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
    # Step 3: The brief is the claim, the question and, for synthesis, what was found about this claim.
    # The coordinator remembers the whole day. None of that is in here, so it can't change this rating.
    parts = [f"Claim {case.claim_id}:\n{json.dumps(case.claim)}", f"Your question: {question}"]
    if subagent == "synthesis":
        parts += [part_of(case, name) for name in ("incident-search", "policy-analysis")]
    return "\n\n".join(parts)


def part_of(case: Case, name: str) -> str:
    """One research subagent's part of the brief. Found, failed and not started must not look the same."""
    lines = [f"{name} found:", *case.findings[name]] if name in case.findings else []
    if error := case.failures.get(name):
        lines.append(f"{name}: FAILED, {error['description']}. What it would have found is unknown.")
        lines += [f"It had found: {json.dumps(part)}" for part in error["partial_results"]]
    return "\n".join(lines) or f"{name}: not started. The claim was judged {case.kind}."


def made_from(case: Case) -> str:
    # Step 7: Code writes into the report what it was made from, and what is missing. If the subagent had
    # to say it, a report without the incidents could look like one that found none.
    names = {"policy-analysis": "policy", "incident-search": "incidents"}
    have = " and ".join(word for name, word in names.items() if name in case.findings)
    text = f"{have or 'no findings'}{' only' if have in names.values() else ''}"
    if failed := [name for name in names if name in case.failures]:
        return f"{text} ({' and '.join(failed)} failed)"
    return text if "incident-search" in case.findings else f"{text} ({case.kind} claim, no search)"
