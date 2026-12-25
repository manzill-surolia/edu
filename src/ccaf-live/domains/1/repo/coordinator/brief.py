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
    # We start an empty list for the other claims that the question names.
    others = []

    # We go through the claims that claims_in(question) finds in the question, each once.
    for claim in claims_in(question):
        # If a claim is not this one (case.claim_id), we append it to others.
        if claim != case.claim_id:
            others.append(claim)

    # If others has anything in it, we refuse the question with a ValueError, before any brief is built: a brief must carry this one claim alone.
    #   raise ValueError(...)  stops here with an error
    #   ', '.join(others)      the other claims as one text: "CL-303"
    if others:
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

    # We start an empty list for the words of the subagents that sent findings.
    found_words = []

    # We go through names.items(): each pair is a subagent's name and its word.
    #   for name, word in ...  takes each pair apart into two names
    for name, word in names.items():
        # If the subagent sent findings (its name is in case.findings), we append its word to found_words.
        if name in case.findings:
            found_words.append(word)

    # We put " and " between the words with " and ".join(): "policy and incidents".
    have = " and ".join(found_words)

    # If have is a single word ("policy" or "incidents" in names.values()), we set only to " only", so "policy only" can't be read as the whole picture.
    if have in names.values():
        only = " only"
    else:
        # If not (two words, or none), we set only to "", so nothing goes behind them.
        only = ""

    # We start the note with an f-string: the words, or "no findings" when there are none, then only.
    #   have or 'no findings'  'no findings' when have is empty
    text = f"{have or 'no findings'}{only}"

    # We start an empty list for the subagents that failed.
    failed = []

    # We go through the two subagents' names in names.
    for name in names:
        # If its error is still kept in case.failures, we append its name to failed.
        if name in case.failures:
            failed.append(name)

    # If a subagent failed, we name it in the note and return the note: "policy only (incident-search failed)".
    #   ' and '.join(failed)  the failed ones as one text
    if failed:
        return f"{text} ({' and '.join(failed)} failed)"

    # If the incident search sent findings, the note needs nothing more, so we return the text as it is.
    if "incident-search" in case.findings:
        return text

    # Without findings from the incident search, we return the note with why nobody searched: "policy only (routine claim, no search)".
    #   {case.kind}  "routine" or "unusual"
    return f"{text} ({case.kind} claim, no search)"
