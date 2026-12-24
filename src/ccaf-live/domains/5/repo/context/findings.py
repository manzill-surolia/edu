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
    # Step 6: Have upstream agents return structured data instead of verbose content, and check it.
    #
    #   Complaint K-118 has five issues, each with its own investigator, and one planner reads what all five found. Five full reports can run to 20,000 characters, and downstream agents have limited context budgets: the causes get lost in them. Short fields of key facts (cause, evidence, action, the log entry as source, severity) are quick to read and easy to check.
    #
    #   Good practice: have subagents return short fixed fields (cause, evidence, source), not long reports, and check them in code before the next agent reads them.
    #   Bad practice: passing each subagent's full report to the next agent unchecked: long reports fill its limited context, and the key facts are easy to miss.
    #
    #   So each investigator must answer in the FINDINGS shape, code checks what the shape can't, and an answer with a problem goes back once with the reason: investigate(client, issue, log) returns the findings, or [] for an issue nobody explained.
    # Two answers at most: the first, and one more after the investigator was told what was wrong.
    for attempt in range(2):
        # ask_in_shape(client, INVESTIGATE, message, FINDINGS) makes Claude fill in the fixed fields, not write a report.
        answer = ask_in_shape(client, INVESTIGATE, message, FINDINGS)
        # problems(answer, issue) checks 1 to 3 findings, texts of at most 160 characters, and a source that is an entry of this log.
        wrong = problems(answer, issue)
        if not wrong:
            return [{"issue": issue, **finding} for finding in answer["findings"]]
        log(f"[6] {issue}, answer {attempt + 1} not accepted: {'; '.join(wrong)}")
        # The reasons go into the next request, so the investigator can correct its answer.
        message += f"\n\nYour last answer was not accepted: {'; '.join(wrong)}."
    # Still not usable: [] makes overview() list the issue as NOT EXPLAINED for a person, so it is never left out.
    return []


# Writes the one text the planner reads: context/long_case.py calls text = overview(found), and
# plan(client, text) sends it to Claude, key findings first, each under its own ## header.
def overview(found: dict[str, list[dict]]) -> str:
    """One short text for the planner. Key findings summaries stand at the beginning of aggregated inputs, where Claude
    reads best: the counts, then every finding, most urgent first, with explicit section headers (## severity: issue)."""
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
