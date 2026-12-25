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


# Names for the types below, from the inside out.
# One finding: an issue's cause, evidence, action, source and severity.
Finding = dict

# The findings of one issue, in a list: three at most.
IssueFindings = list[Finding]

# Each issue -> its findings: {"new card": [finding], "loan rate": []}
AllFindings = dict[str, IssueFindings]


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


# investigate(): asks one investigator for the findings of one issue; [] when two answers in a row can't be used.
#   def investigate(...)  makes a function with this name
#   client                input: the connection to the model
#   issue: str            input: the issue's name, "new card"
#   log=quiet             input: where the log lines go; quiet drops them
#   -> IssueFindings      returns a list of findings, each one a dict
def investigate(client, issue: str, log=quiet) -> IssueFindings:
    # The first message: the issue, an empty line, then the issue's log entries.
    #   f"..."                     a text; each { } is filled with a value
    #   \n\n                       two line breaks: an empty line between
    #   case_files.as_text(issue)  the 20 entries of its log, one per line
    message = f"Issue: {issue}\n\n{case_files.as_text(issue)}"

    #   Good practice: have subagents return short fixed fields (cause, evidence, source), not long reports, and check them in code before the next agent reads them.

    #   Bad practice: passing each subagent's full report to the next agent unchecked: long reports fill its limited context, and the key facts are easy to miss.

    # Step 6:

    # We give the investigator two tries at most (range(2) counts 0 and 1 as attempt).
    for attempt in range(2):
        # ask_in_shape(client, INVESTIGATE, message, FINDINGS) has the model fill in the fixed fields, not write a report; it returns None if nothing usable came back.
        answer = ask_in_shape(client, INVESTIGATE, message, FINDINGS)

        # problems(answer, issue) checks 1 to 3 findings, texts of at most 160 characters, and a source that is an entry of this log; it returns what is wrong.
        wrong = problems(answer, issue)

        # If nothing is wrong, we return each finding with its issue in front.
        #   not wrong              true when the list wrong is empty
        #   for finding in ...     goes through the answer's findings
        #   {"issue": issue, ...}  a new dict that starts with the issue
        #   **finding              copies the finding's own fields into it
        #   [...]                  the brackets make a list of these dicts
        if not wrong:
            return [{"issue": issue, **finding} for finding in answer["findings"]]

        # We log that this answer was not accepted, and why.
        #   attempt + 1       1 for the first answer, 2 for the second
        #   '; '.join(wrong)  the reasons as one text, "; " between them
        log(f"[6] {issue}, answer {attempt + 1} not accepted: {'; '.join(wrong)}")

        # The reasons go at the end of the next request, so the investigator can correct its answer.
        #   message += ...    adds the new text at the end of message
        #   \n\n              an empty line in front of it
        #   '; '.join(wrong)  the reasons as one text
        message += f"\n\nYour last answer was not accepted: {'; '.join(wrong)}."

    # Still not usable: [] makes overview() list the issue as NOT EXPLAINED for a person, so it is never left out.
    return []


# overview(): one short text for the planner, with key findings summaries at the beginning of aggregated inputs and explicit section headers.
#   def overview(...)   makes a function with this name
#   found: AllFindings  input: each issue -> its findings, as
#                       investigate() returned them
#   -> str              returns the text; long_case.py calls
#                       text = overview(found), then plan(client, text)
def overview(found: AllFindings) -> str:
    # We gather every finding in one list, all_findings, which starts empty.
    all_findings = []

    # We go through found.values(): the lists of findings, one list per issue.
    for of_issue in found.values():
        # We go through this list's findings and append each one to all_findings, in the order it came.
        for finding in of_issue:
            all_findings.append(finding)

    # sorted() makes a new list of all the findings, the most urgent first.
    #   ORDER.index(f["severity"])  0 for "critical", up to 3 for "low"
    #   key=lambda f: ...           a small function: what to sort by
    #   sorted(...)                 a new list, the lowest number first
    findings = sorted(all_findings, key=lambda f: ORDER.index(f["severity"]))

    # We start gaps as an empty list: it will hold the issues that have no finding, which a person has to look at.
    gaps = []

    # We go through found.items(): pairs of an issue and its list of findings, taken apart into two names.
    for issue, of_issue in found.items():
        # If the issue's list of findings is empty, we append the issue's name to gaps.
        if not of_issue:
            gaps.append(issue)

    # The text starts with one line of counts: the summary, where the model reads best.
    #   [f"..."]              a list with one text in it
    #   case_files.COMPLAINT  the complaint's number, "K-118"
    #   len(found)            how many issues there are: 5
    #   len(findings)         how many findings there are
    parts = [f"COMPLAINT {case_files.COMPLAINT}: {len(found)} issues, {len(findings)} findings, most urgent first"]

    # Then each finding gets a part of its own, under a ## header.
    #   parts += [...]                    adds the new list's items to parts
    #   for f in findings                 goes through the sorted findings
    #   ## {f['severity']}: {f['issue']}  the header: "## high: new card"
    #   \n                                a line break before the next field
    #   ({f['source']})                   the entry it rests on: "(E-209)"
    parts += [f"## {f['severity']}: {f['issue']}\ncause: {f['cause']}\nevidence ({f['source']}): {f['evidence']}\naction: {f['action']}"
              for f in findings]

    # An issue without findings gets a header too, so the planner can't leave it out.
    #   for issue in gaps          goes through the issues nobody explained
    #   ## NOT EXPLAINED: {issue}  the header, with the issue's name
    #   \nA person has to ...      the line under it, the same every time
    parts += [f"## NOT EXPLAINED: {issue}\nA person has to look at it. Say so in the plan." for issue in gaps]

    # We return the parts as one text ("\n\n".join puts an empty line between them).
    return "\n\n".join(parts)


def plan(client, text: str) -> str:
    return ask(client, PLAN, text) or "[no plan came back]"


def without_cause(plan_text: str) -> list[str]:
    """The issues for which the plan names none of the entries that explain them."""
    return [issue for issue in case_files.CASE_FILES if not any(e in plan_text for e in case_files.cause_entries(issue))]
