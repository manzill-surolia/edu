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


def compare(findings: dict[str, dict]) -> tuple[list, list]:
    """Pairs of finding ids that contradict each other, and pairs that show a change over time."""
    # Step 3: Compare the findings that measure the same thing.
    #   Why: two sources with different values are a conflict to keep.
    #   - Whatever their years: the method may differ too; synthesis says why.
    #   - In one source, two known, different years are a change over time.
    #   - Else two values in one source describe different things in it
    #     (pale pavement and shade sails, say): no conflict.
    conflicts, changes = [], []
    for (a, fa), (b, fb) in combinations(findings.items(), 2):
        same_measure = fa["measure"] == fb["measure"] != "other"
        if same_measure and None not in (fa["value"], fb["value"]) and fa["value"] != fb["value"]:
            if fa["url"] != fb["url"]:
                conflicts.append([a, b])
            elif None not in (fa["data_year"], fb["data_year"]) and fa["data_year"] != fb["data_year"]:
                changes.append([a, b])
    return conflicts, changes


def one_sided(points: list[dict], conflicts: list) -> list[str]:
    """The conflicts that no single point shows with both findings (coordinator/pipeline.py checks its conclusions with this)."""
    return [f"{a} and {b} disagree: keep both values in one point" for a, b in conflicts
            if not any({a, b} <= set(p["finding_ids"]) for p in points)]


def problems_in(conclusions: dict, findings: dict, conflicts: list) -> list[str]:
    contested = [{p["finding_id"] for p in c["positions"]} for c in conclusions["contested"]]
    stated = {i for e in conclusions["established"] for i in e["finding_ids"]}
    used = stated.union(*contested)
    problems = [f"{a} and {b} disagree: keep both under one contested topic" for a, b in conflicts
                if not any({a, b} <= ids for ids in contested)]
    disputed = {i for pair in conflicts if any(set(pair) <= ids for ids in contested) for i in pair}
    problems += [f"{i} is contested: take it out of the established points" for i in sorted(disputed & stated)]
    problems += [f"{i} is not in the conclusions" for i in findings if i not in used]
    return problems + [f"{i} is not a finding" for i in sorted(used - set(findings))]


def write_conclusions(client, findings: dict, conflicts: list, changes: list, log=quiet) -> tuple[dict, list[str]]:
    """The conclusions, and the problems that were still in them after the last draft."""
    problems: list[str] = []
    for attempt in range(1, MAX_DRAFTS + 1):
        # Step 4: Give synthesis the full records and what the comparison found.
        #   Why: it can then name both sides of a conflict, by finding id.
        prompt = ("Write the conclusions from these findings. Use every finding. "
                  "Code has already checked each excerpt against its source.\n"
                  f"<findings>{json.dumps(findings, ensure_ascii=False)}</findings>\n"
                  f"<conflicts>{conflicts}</conflicts>\n<changes_over_time>{changes}</changes_over_time>")
        if problems:
            prompt += f"\nYour previous conclusions had these problems: {'; '.join(problems)}"
        draft = run_subagent(client, SYNTHESIS, prompt, CONCLUSIONS)
        log(f"[4] draft {attempt}: {len(draft['established'])} established, {len(draft['contested'])} contested")

        # Step 5: Check the draft before anyone reads it.
        #   Why: a conflict may lose a side, or be stated as settled.
        #   - Is every finding used?
        #   - If not, say what is missing and ask again.
        problems = problems_in(draft, findings, conflicts)
        log("[5]   " + ("; ".join(problems) or "both sides kept, every finding used"))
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
