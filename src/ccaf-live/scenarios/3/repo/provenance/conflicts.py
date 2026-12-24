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


#   Good practice: compare findings on the same measure in code: two sources with different values are a conflict, one source in two different years is a change over time.

#   Bad practice: treating every pair of different numbers as a contradiction: a fall from 412 to 298 in one plan over two years reads as a dispute, not a trend.

def compare(findings: dict[str, dict]) -> tuple[list, list]:
    """Pairs of finding ids that contradict each other, and pairs that show a change over time."""
    # Step 3:

    conflicts, changes = [], []
    # combinations(findings.items(), 2) looks at every pair of findings once.
    for (a, fa), (b, fb) in combinations(findings.items(), 2):
        # Only findings of the same measure, never "other", and with two known, different values are compared.
        same_measure = fa["measure"] == fb["measure"] != "other"
        if same_measure and None not in (fa["value"], fb["value"]) and fa["value"] != fb["value"]:
            # Two urls are two sources, so the pair is a conflict whatever their years: their methods may differ, and synthesis says why.
            if fa["url"] != fb["url"]:
                conflicts.append([a, b])
            # Two values of one source are a change over time only with two known, different data_year values; else they describe two things in it, such as pavement and shade sails.
            elif None not in (fa["data_year"], fb["data_year"]) and fa["data_year"] != fb["data_year"]:
                changes.append([a, b])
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


def write_conclusions(client, findings: dict, conflicts: list, changes: list, log=quiet) -> tuple[dict, list[str]]:
    """The conclusions, and the problems that were still in them after the last draft."""
    problems: list[str] = []
    for attempt in range(1, MAX_DRAFTS + 1):
        #   Good practice: give the synthesis agent every finding in full, the conflicts code found, and separate sections for settled and contested points, so it doesn't pick one value.

        #   Bad practice: giving synthesis short summaries without the conflicts marked: it may settle on one study's number and state it as fact.

        # Step 4:

        prompt = ("Write the conclusions from these findings. Use every finding. "
                  "Code has already checked each excerpt against its source.\n"
                  f"<findings>{json.dumps(findings, ensure_ascii=False)}</findings>\n"
                  f"<conflicts>{conflicts}</conflicts>\n<changes_over_time>{changes}</changes_over_time>")
        # From the second draft on, the prompt also names what was wrong with the last one.
        if problems:
            prompt += f"\nYour previous conclusions had these problems: {'; '.join(problems)}"
        # run_subagent(client, SYNTHESIS, prompt, CONCLUSIONS) asks for one position per finding under each contested topic, never merged.
        draft = run_subagent(client, SYNTHESIS, prompt, CONCLUSIONS)
        log(f"[4] draft {attempt}: {len(draft['established'])} established, {len(draft['contested'])} contested")

        #   Good practice: check each draft in code for conflicts that lost a side or findings left out, and send it back with the problems named, up to a set number of tries.

        #   Bad practice: accepting the first draft because it reads well: a contested number can end up stated as settled, and the source that disagreed simply disappears.

        # Step 5:

        problems = problems_in(draft, findings, conflicts)
        log("[5]   " + ("; ".join(problems) or "both sides kept, every finding used"))
        # A clean draft ends the loop; otherwise the next round sends these problems back, up to MAX_DRAFTS drafts.
        if not problems:
            break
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
