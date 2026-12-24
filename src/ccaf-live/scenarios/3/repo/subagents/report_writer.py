"""
The report-writer subagent, and the code that cites its sentences.

  - The writer returns sentences with finding ids.
  - Code turns the ids into numbered sources.
"""

from __future__ import annotations

import json

from subagents.runner import Subagent, run_subagent
from tools.schema import IDS, TEXT, json_format, obj
from tools.scoped import TOOLS_FOR

REPORT_WRITER = Subagent(
    name="report-writer",
    description="Turns a finished synthesis into a short report for city staff.",
    prompt="You write short, plain reports for city staff from the points in your prompt. Add no new facts.",
    tools=TOOLS_FOR["report-writer"])

SECTION = obj(heading=TEXT, sentences={"type": "array", "items": obj(text=TEXT, finding_ids=IDS)})
REPORT = json_format(title=TEXT, sections={"type": "array", "items": SECTION})


def write_report(client, points: list[dict]) -> dict:
    # Step 5: Ask the writer for sentences with finding ids, never urls.
    #   Why: code adds the sources, so none can be mistyped.
    prompt = ("Write the report. Give each sentence its finding ids.\n"
              f"<points>{json.dumps(points, ensure_ascii=False)}</points>")
    return run_subagent(client, REPORT_WRITER, prompt, REPORT)


def with_sources(report: dict, findings: dict[str, dict]) -> tuple[list[str], str]:
    """The report's lines with numbered sources, and one line that says what is wrong with its citations."""
    sources, unknown, unsourced = [], [], 0
    lines = [f"# {report['title']}"]
    for section in report["sections"]:
        lines.append(f"\n## {section['heading']}")
        for item in section["sentences"]:
            # Step 6: Check every citation while numbering the sources.
            #   Why: a sentence without a real source must not pass as fact.
            #   - A finding id that doesn't exist is marked in the text.
            #   - So is a sentence with no source.
            urls = list(dict.fromkeys(findings[i]["url"] for i in item["finding_ids"] if i in findings))
            sources += [u for u in urls if u not in sources]
            bad = [i for i in item["finding_ids"] if i not in findings]
            marks = [f"[{sources.index(u) + 1}]" for u in urls] or ["[NO SOURCE]"]
            lines.append(f"{item['text']} " + "".join(marks + [f"[UNKNOWN: {i}]" for i in bad]))

            unknown += bad
            unsourced += not urls
    names = {f["url"]: f"{f['source_name']}, {f['published']}" for f in findings.values()}
    lines += ["\n## Sources"] + [f"[{n}] {names[u]}\n    {u}" for n, u in enumerate(sources, 1)]
    return lines, f"{len(sources)} sources, {unsourced} sentence(s) without one, {len(unknown)} unknown id(s)"
