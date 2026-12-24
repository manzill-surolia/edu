"""
The report-writer subagent, and the code that cites its sentences.

  - The subagent that generates reports for city staff.
  - The writer returns sentences with finding ids.
  - Code turns the ids into numbered sources.
"""

from __future__ import annotations

import json

from subagents.runner import Subagent, run_subagent
from tools.schema import IDS, TEXT, json_format, obj
from tools.scoped import TOOLS_FOR

# The report-writer subagent: it writes from the points in its prompt, with no tools at all.
# Run as run_subagent(client, REPORT_WRITER, prompt, REPORT) in write_report() below.
# In Claude Code it is .claude/agents/report-writer.md; in the Agent SDK, an AgentDefinition.
REPORT_WRITER = Subagent(
    name="report-writer",
    description="Turns a finished synthesis into a short report for city staff.",
    prompt="You write short, plain reports for city staff from the points in your prompt. Add no new facts.",
    tools=TOOLS_FOR["report-writer"])

SECTION = obj(heading=TEXT, sentences={"type": "array", "items": obj(text=TEXT, finding_ids=IDS)})
REPORT = json_format(title=TEXT, sections={"type": "array", "items": SECTION})


def write_report(client, points: list[dict]) -> dict:
    # Step 5: Have the subagent that generates reports write sentences with finding ids, never urls.
    #
    #   A writer that copied urls into its sentences could mistype one or drop it, and a reader would trust a sentence whose source can't be found; an id such as F3 is short, and code can check it.
    #
    #   Good practice: have Claude cite short ids for its sources and never retype urls, so code can check each id and add the real source itself.
    #   Bad practice: asking the writer to paste urls into its text and publishing them unchecked: a model can garble or invent a url, and nothing shows it until a reader clicks.
    #
    #   So the writer gets the points with their finding ids and returns REPORT, sections of sentences that each carry their finding_ids: write_report(client, points) asks for it.
    # The points go in as JSON with their finding ids; the writer has no tools, and its prompt says to add no new facts.
    prompt = ("Write the report. Give each sentence its finding ids.\n"
              f"<points>{json.dumps(points, ensure_ascii=False)}</points>")
    # run_subagent(client, REPORT_WRITER, prompt, REPORT) returns the report as data, with ids and no urls.
    return run_subagent(client, REPORT_WRITER, prompt, REPORT)


def with_sources(report: dict, findings: dict[str, dict]) -> tuple[list[str], str]:
    """The report's lines with numbered sources, and one line that says what is wrong with its citations."""
    sources, unknown, unsourced = [], [], 0
    lines = [f"# {report['title']}"]
    for section in report["sections"]:
        lines.append(f"\n## {section['heading']}")
        for item in section["sentences"]:
            # Step 6: Turn finding ids into cited reports: check every citation while numbering the sources.
            #
            #   If the writer gave a sentence the id F9 and there is no F9, or gave it no id at all, the sentence would look as well sourced as the others: a reader must see at once that nothing backs it.
            #
            #   Good practice: check every cited id in code and mark a sentence with no source or an unknown id in the text itself, so an unbacked sentence can't pass as fact.
            #   Bad practice: printing citations without checking each id against the findings: a sentence whose id leads nowhere looks just as sourced as one that is backed.
            #
            #   So code looks up each sentence's finding_ids, numbers each new url once, and marks what has no source: with_sources(report, findings) returns the lines and a count of what is wrong.
            # The urls of the sentence's findings, each once; an id that is no finding gives no url.
            urls = list(dict.fromkeys(findings[i]["url"] for i in item["finding_ids"] if i in findings))
            # A url seen for the first time gets the next number, so a source cited twice keeps one number.
            sources += [u for u in urls if u not in sources]
            # Ids that are no finding are kept apart, to be marked [UNKNOWN: id] in the text.
            bad = [i for i in item["finding_ids"] if i not in findings]
            # The sentence gets its source numbers, or [NO SOURCE] when none of its ids leads to a source.
            marks = [f"[{sources.index(u) + 1}]" for u in urls] or ["[NO SOURCE]"]
            lines.append(f"{item['text']} " + "".join(marks + [f"[UNKNOWN: {i}]" for i in bad]))

            unknown += bad
            unsourced += not urls
    names = {f["url"]: f"{f['source_name']}, {f['published']}" for f in findings.values()}
    lines += ["\n## Sources"] + [f"[{n}] {names[u]}\n    {u}" for n, u in enumerate(sources, 1)]
    return lines, f"{len(sources)} sources, {unsourced} sentence(s) without one, {len(unknown)} unknown id(s)"
