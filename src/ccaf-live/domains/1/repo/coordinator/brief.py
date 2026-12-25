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

# Names for the types below, from the inside out.
# What one subagent sent back: the last message of each run that worked.
Answers = list[str]

# Each subagent -> what it sent back: {"policy-analysis": ["Policy ..."]}
Findings = dict[str, Answers]


@dataclass
class Case:
    claim: dict  # the claim file: customer, policy, damage, amount, area
    kind: str = ""  # routine or unusual, as judged by the coordinator
    why: str = ""  # its reason, for the desk only: it could mention another claim, so no brief quotes it
    findings: Findings = field(default_factory=dict)  # subagent -> what it sent back, in order
    failures: dict[str, dict] = field(default_factory=dict)  # subagent -> its error, until it succeeds
    started: list[str] = field(default_factory=list)  # the subagents, in order
    report: dict | None = None  # what the last run of synthesis filed

    @property
    def claim_id(self) -> str:
        return self.claim["claim_id"]


def claims_in(text: str) -> list[str]:
    """The claims a text names, each once."""
    return sorted(set(re.findall(r"\bCL-\d+\b", text)))


# write_brief(): builds the one message that a subagent starts with.
#   def write_brief(...)  makes a function with this name
#   case: Case            input: what the desk knows about this one claim
#   subagent: str         input: who gets the brief, "policy-analysis"
#   question: str         input: what the coordinator wants to know
#   -> str                returns the brief as one text
def write_brief(case: Case, subagent: str, question: str) -> str:
    # A question that names another claim is refused, before any brief is built.
    #   others := [...]        makes a list and names it, inside the if
    #   claims_in(question)    the claims that the question names
    #   if c != case.claim_id  keeps those that are not this claim
    #   if (a list)            true when the list has anything in it
    #   raise ValueError(...)  stops here with an error
    #   ', '.join(others)      the other claims as one text: "CL-303"
    if others := [c for c in claims_in(question) if c != case.claim_id]:
        raise ValueError(f"the question names {', '.join(others)}. Ask about {case.claim_id} only.")

    #   Good practice: build each subagent's brief in code from the current task's facts only, because the model treats whatever is in its context as possible evidence.

    #   Bad practice: forwarding the coordinator's whole history: facts from earlier tasks ride along, and a subagent may rate this task on another one's evidence.

    # Step 3:

    # We start the list of parts with two texts: the claim file, and the question.
    #   [A, B]                  a list with two items
    #   f"..."                  a text; each { } is filled with a value
    #   \n                      a line break: the file starts on a new line
    #   json.dumps(case.claim)  writes the claim file as JSON text
    parts = [f"Claim {case.claim_id}:\n{json.dumps(case.claim)}", f"Your question: {question}"]

    # Only synthesis also gets what the two research subagents found for this claim.
    #   parts += [...]       adds the items of the new list to parts
    #   part_of(case, name)  one subagent's part, as a text: what it found,
    #                        that it failed, or that it never started
    #   for name in (...)    goes through the two names in the brackets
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

# made_from(): writes what a report was built from, and what was missing.
#   def made_from(...)  makes a function with this name
#   case: Case          input: what the desk knows about this one claim
#   -> str              returns a short note: "policy and incidents"
def made_from(case: Case) -> str:
    # Step 7:

    # We keep a dict from each research subagent's name to the short word the note uses for it.
    names = {"policy-analysis": "policy", "incident-search": "incidents"}

    # The words of the subagents that sent findings: "policy and incidents".
    #   names.items()             pairs: a subagent's name and its word
    #   for name, word in ...     takes each pair apart into two names
    #   if name in case.findings  keeps it only when it sent findings
    #   " and ".join(...)         puts " and " between the words
    have = " and ".join(word for name, word in names.items() if name in case.findings)

    # The start of the note. A single word gets " only", so "policy only" can't be read as the whole picture.
    #   f"{...}{...}"           a text made of two values, side by side
    #   have or 'no findings'   'no findings' when have is empty
    #   ' only' if ... else ''  " only" when the test is true, else nothing
    #   have in names.values()  true when have is "policy" or "incidents"
    text = f"{have or 'no findings'}{' only' if have in names.values() else ''}"

    # A subagent that failed is named in the note: "policy only (incident-search failed)".
    #   failed := [...]           makes a list and names it, inside the if
    #   for name in names         goes through the two subagents' names
    #   if name in case.failures  keeps one whose error is still kept
    #   if (a list)               true when the list has anything in it
    #   ' and '.join(failed)      the failed ones as one text
    if failed := [name for name in names if name in case.failures]:
        return f"{text} ({' and '.join(failed)} failed)"

    # Without findings from the incident search, the note says why: "policy only (routine claim, no search)".
    #   A if ... else B            A, the text alone, when the test is true
    #   "incident-search" in ...   true when the search sent findings
    #   f"{text} (... no search)"  B: the text, then why nobody searched
    #   {case.kind}                "routine" or "unusual"
    return text if "incident-search" in case.findings else f"{text} ({case.kind} claim, no search)"
