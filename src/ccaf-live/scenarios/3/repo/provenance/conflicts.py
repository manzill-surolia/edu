"""
Find where sources disagree, and send back conclusions that hide it.

  - Code compares the findings that measure the same thing.
  - A draft that drops a side, or a finding, is sent back.
"""

from __future__ import annotations

import json
from itertools import combinations

from provenance.claims import cite
from subagents.runner import quiet, run_subagent
from subagents.synthesis import SYNTHESIS
from tools.schema import IDS, TEXT, json_format, obj

MAX_DRAFTS = 3
CONCLUSIONS = json_format(
    established={"type": "array", "description": "Points no finding contradicts",
                 "items": obj(text=TEXT, finding_ids=IDS)},
    contested={"type": "array", "description": "Points where findings disagree. One position per finding, never merged",
               "items": obj(topic=TEXT,
                            positions={"type": "array", "items": obj(finding_id=TEXT, text=TEXT)},
                            why_they_differ={"type": "string", "description": "Method or scope, or 'unknown'"})})

# A name for the type below.
# The last draft of the conclusions, and the problems still in it.
CheckedDraft = tuple[dict, list[str]]


#   Good practice: compare findings on the same measure in code: two sources with different values are a conflict, one source in two different years is a change over time.

#   Bad practice: treating every pair of different numbers as a contradiction: a fall from 412 to 298 in one plan over two years reads as a dispute, not a trend.

# compare(): finds the pairs of findings that contradict each other, and the pairs that show a change over time.
#   def compare(...)           makes a function with this name; main() in
#                              provenance/claims.py, and conclude() and
#                              left_out() in coordinator/pipeline.py call it
#   findings: dict[str, dict]  input: each id -> its record, "F1" -> the
#                              street-trees finding
#   -> tuple[list, list]       returns two lists of id pairs: the
#                              conflicts [["F1", "F2"]] and the changes
#                              over time [["F3", "F4"]]
def compare(findings: dict[str, dict]) -> tuple[list, list]:
    # Step 3:

    # We start an empty list for the conflicts.
    conflicts = []

    # We start an empty list for the changes over time.
    changes = []

    # combinations() gives every pair of findings once, each finding as its id and its record.
    #   findings.items()      each id with its record: ("F1", {...})
    #   combinations(..., 2)  every pair of them, each pair once
    #   (a, fa), (b, fb)      fills four names from each pair: the
    #                         ids a and b, the records fa and fb
    for (a, fa), (b, fb) in combinations(findings.items(), 2):
        # same_measure is True when both findings have the same measure and it isn't "other" (a chained comparison: `a == b != c` checks both at once).
        #   fa["measure"] == fb["measure"]  both measure the same thing
        #   ... != "other"                  and that thing is not "other"
        same_measure = fa["measure"] == fb["measure"] != "other"

        # We compare only findings of the same measure, with two known values that differ.
        #   same_measure and ...                    all three must be true
        #   None not in (fa["value"], fb["value"])  both values are known
        #   fa["value"] != fb["value"]              and they differ
        if same_measure and None not in (fa["value"], fb["value"]) and fa["value"] != fb["value"]:
            # Two urls are two sources, so we append the pair to conflicts whatever their years: their methods may differ, and synthesis says why.
            if fa["url"] != fb["url"]:
                conflicts.append([a, b])
            # Otherwise (elif), two values of one source are a change over time only with two known, different data_year values; else they describe two things in it, such as pavement and shade sails.
            #   None not in (...)                   both years are known
            #   fa["data_year"] != fb["data_year"]  and they differ
            elif None not in (fa["data_year"], fb["data_year"]) and fa["data_year"] != fb["data_year"]:
                changes.append([a, b])

    # We return both lists.
    return conflicts, changes


def one_sided(points: list[dict], conflicts: list) -> list[str]:
    """The conflicts that no single point shows with both findings (coordinator/pipeline.py checks its conclusions with this)."""
    problems = []
    for a, b in conflicts:
        # {a, b} <= set(p["finding_ids"]) asks whether point p cites both findings; if no point does, the conflict is one-sided.
        if not any({a, b} <= set(p["finding_ids"]) for p in points):
            problems.append(f"{a} and {b} disagree: keep both values in one point")
    return problems


def problems_in(conclusions: dict, findings: dict, conflicts: list) -> list[str]:
    contested = [{p["finding_id"] for p in c["positions"]} for c in conclusions["contested"]]
    stated = {i for e in conclusions["established"] for i in e["finding_ids"]}
    used = stated.union(*contested)
    problems = []
    for a, b in conflicts:
        # A conflict must sit under one contested topic: one set of ids in contested holds both a and b.
        if not any({a, b} <= ids for ids in contested):
            problems.append(f"{a} and {b} disagree: keep both under one contested topic")
    disputed = {i for pair in conflicts if any(set(pair) <= ids for ids in contested) for i in pair}
    problems += [f"{i} is contested: take it out of the established points" for i in sorted(disputed & stated)]
    problems += [f"{i} is not in the conclusions" for i in findings if i not in used]
    return problems + [f"{i} is not a finding" for i in sorted(used - set(findings))]


# write_conclusions(): asks synthesis for conclusions and sends a draft back with its problems, up to MAX_DRAFTS drafts.
#   def write_conclusions(...)  makes a function with this name; main() in
#                               provenance/claims.py and the tests call it
#   client                      the connection to the model
#   findings: dict              input: each id -> its record, "F1" -> ...
#   conflicts: list             input: the id pairs that disagree,
#                               [["F1", "F2"]]
#   changes: list               input: the id pairs that show a change
#                               over time, [["F3", "F4"]]
#   log=quiet                   where the log goes; quiet writes it nowhere
#   -> CheckedDraft             returns the last draft, and the problems
#                               still in it: [] when it is clean
def write_conclusions(client, findings: dict, conflicts: list, changes: list, log=quiet) -> CheckedDraft:
    # We start problems empty: the first draft has nothing to fix yet.
    problems: list[str] = []

    # We ask for up to MAX_DRAFTS drafts; attempt counts 1, 2, 3 (range(1, MAX_DRAFTS + 1)).
    for attempt in range(1, MAX_DRAFTS + 1):
        #   Good practice: give the synthesis agent every finding in full, the conflicts code found, and separate sections for settled and contested points, so it doesn't pick one value.

        #   Bad practice: giving synthesis short summaries without the conflicts marked: it may settle on one study's number and state it as fact.

        # Step 4:

        # The prompt asks for conclusions that use every finding, and holds all the findings in full, the conflicts and the changes over time.
        #   ("..." "...")              texts side by side become one text
        #   f"<findings>{...}"         a text with a value in each { }
        #   json.dumps(findings, ...)  every finding in full, as JSON
        #   ensure_ascii=False         keeps "°C" as it is, not as \u00b0
        #   {conflicts}                the pairs: [['F1', 'F2']]
        prompt = ("Write the conclusions from these findings. Use every finding. "
                  "Code has already checked each excerpt against its source.\n"
                  f"<findings>{json.dumps(findings, ensure_ascii=False)}</findings>\n"
                  f"<conflicts>{conflicts}</conflicts>\n<changes_over_time>{changes}</changes_over_time>")

        # If problems is not empty (from the second draft on), we add (`+=`) what was wrong with the last draft to the end of the prompt.
        #   prompt += f"..."     adds this text at the end of prompt
        #   '; '.join(problems)  the problems in one text, "; " between
        if problems:
            prompt += f"\nYour previous conclusions had these problems: {'; '.join(problems)}"

        # We ask synthesis with run_subagent(client, SYNTHESIS, prompt, CONCLUSIONS) for established and contested points, with one position per finding under each contested topic, never merged.
        draft = run_subagent(client, SYNTHESIS, prompt, CONCLUSIONS)

        # We log the draft's number and how many established and contested points it has: "[4] draft 1: 2 established, 0 contested".
        #   {attempt}                  the draft's number, 1
        #   len(draft['established'])  how many established points
        #   len(draft['contested'])    how many contested topics
        log(f"[4] draft {attempt}: {len(draft['established'])} established, {len(draft['contested'])} contested")

        #   Good practice: check each draft in code for conflicts that lost a side or findings left out, and send it back with the problems named, up to a set number of tries.

        #   Bad practice: accepting the first draft because it reads well: a contested number can end up stated as settled, and the source that disagreed simply disappears.

        # Step 5:

        # problems_in() lists conflicts not kept under one contested topic, contested findings stated as established, findings left out and ids that are no finding.
        problems = problems_in(draft, findings, conflicts)

        # We log the problems joined with "; ", or (`or`) that both sides were kept and every finding used.
        #   "; ".join(problems)  the problems in one text; "" when none
        #   ... or "both ..."    that text, or this one when it is empty
        #   "..." + (...)        the step's mark "[5]" in front of it
        log("[5]   " + ("; ".join(problems) or "both sides kept, every finding used"))

        # If the draft is clean (no problems), break ends the loop; otherwise the next round sends these problems back, up to MAX_DRAFTS drafts.
        if not problems:
            break

    # We return the last draft and the problems still in it.
    return draft, problems


def as_text(conclusions: dict, problems: list[str], findings: dict) -> list[str]:
    """The report as a reader sees it, with a source behind every line."""
    lines = ["    ESTABLISHED"]
    for item in conclusions["established"]:
        lines.append(f"    - {item['text']}")
        lines += [f"      {source}" for source in dict.fromkeys(cite(i, findings) for i in item["finding_ids"])]
    lines.append("    CONTESTED")
    for item in conclusions["contested"]:
        lines.append(f"    - {item['topic']}")
        for position in item["positions"]:
            lines += [f"      * {position['text']}", f"        {cite(position['finding_id'], findings)}"]
        lines.append(f"      Why they differ: {item['why_they_differ']}")
    return lines + ([f"    NOT FIXED: {'; '.join(problems)}"] if problems else [])
