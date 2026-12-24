"""Investigators that hand over findings in short fields, not a report.

Each issue of a complaint gets an investigator with its own log.
  - Code checks what it hands over: at most three findings, short
    texts, and an entry number that is really in the log.
  - overview() puts them in one text.
"""

from __future__ import annotations

from agent.answers import TEXT, ask, ask_in_shape, list_of, shape
from backend import case_files
from context.case_facts import quiet

LONGEST = 160  # characters in one field
MOST = 3  # findings for one issue
ORDER = ["critical", "high", "medium", "low"]

# The short field stands last: the docs warn that a list can end too
# early when each entry ends with a long text.
FINDINGS = shape(findings=list_of(shape(cause=TEXT, evidence=TEXT, action=TEXT, source=TEXT, severity={"type": "string", "enum": ORDER})))

INVESTIGATE = f"""You investigate one issue of a customer's complaint at Reedmoor Bank, a small bank. The message has the log \
entries of this issue. Most of them are routine.

Return the findings that explain the issue, {MOST} at most. For each one: the cause in one sentence, the evidence in one \
sentence, the exact action that repairs it, the number of the entry it rests on as source, and the severity. Keep every text \
under {LONGEST} characters. Critical means that the customer loses money or safety soon if nobody acts."""

PLAN = """You write the plan for a customer's complaint at Reedmoor Bank, a small bank. Write one line for every issue: the exact \
action that removes its cause, and in brackets the number of the log entry it rests on, such as (E-112). Most urgent first."""


def problems(answer: dict | None, issue: str) -> list[str]:
    """What is wrong with an investigator's answer. The API guarantees the fields. Length and truth are checked here."""
    if answer is None:
        return ["there was no complete answer"]
    entries = {e["entry"] for e in case_files.case_file(issue)}
    found = answer["findings"]
    wrong = [] if 1 <= len(found) <= MOST else [f"{len(found)} findings, and it has to be 1 to {MOST}"]
    for finding in found:
        wrong += [f"{name} has {len(finding[name])} characters, and it has to be 1 to {LONGEST}"
                  for name in ("cause", "evidence", "action") if not 0 < len(finding[name].strip()) <= LONGEST]
        if finding["source"] not in entries:
            wrong.append(f"source {finding['source'] or 'missing'} is not an entry of this log")
    return wrong


def investigate(client, issue: str, log=quiet) -> list[dict]:
    """The findings for one issue. [] when two answers in a row can't be used."""
    message = f"Issue: {issue}\n\n{case_files.as_text(issue)}"
    # Step 6: Ask each investigator for short fields, and check them.
    #   Why: a long report hides its findings; short fields can be checked.
    #   - An answer with a problem goes back once, with the reason.
    #   - Then the issue is handed over as "not explained", never left out.
    for attempt in range(2):
        answer = ask_in_shape(client, INVESTIGATE, message, FINDINGS)
        wrong = problems(answer, issue)
        if not wrong:
            return [{"issue": issue, **finding} for finding in answer["findings"]]
        log(f"[6] {issue}, answer {attempt + 1} not accepted: {'; '.join(wrong)}")
        message += f"\n\nYour last answer was not accepted: {'; '.join(wrong)}."
    return []


def overview(found: dict[str, list[dict]]) -> str:
    """One short text for the planner: how much there is, then every finding, the most urgent one first."""
    findings = sorted((f for of_issue in found.values() for f in of_issue), key=lambda f: ORDER.index(f["severity"]))
    gaps = [issue for issue, of_issue in found.items() if not of_issue]
    parts = [f"COMPLAINT {case_files.COMPLAINT}: {len(found)} issues, {len(findings)} findings, most urgent first"]
    parts += [f"## {f['severity']}: {f['issue']}\ncause: {f['cause']}\nevidence ({f['source']}): {f['evidence']}\naction: {f['action']}"
              for f in findings]
    parts += [f"## NOT EXPLAINED: {issue}\nA person has to look at it. Say so in the plan." for issue in gaps]
    return "\n\n".join(parts)


def plan(client, text: str) -> str:
    return ask(client, PLAN, text) or "[no plan came back]"


def without_cause(plan_text: str) -> list[str]:
    """The issues for which the plan names none of the entries that explain them."""
    return [issue for issue in case_files.CASE_FILES if not any(e in plan_text for e in case_files.cause_entries(issue))]
