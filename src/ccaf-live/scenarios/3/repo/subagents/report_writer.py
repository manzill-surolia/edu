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


#   Good practice: have the model cite short ids for its sources and never retype urls, so code can check each id and add the real source itself.

#   Bad practice: asking the writer to paste urls into its text and publishing them unchecked: a model can garble or invent a url, and nothing shows it until a reader clicks.

# We define write_report(): it asks the report-writer subagent for the report as data, each sentence with its finding ids (-> dict).
def write_report(client, points: list[dict]) -> dict:
    # Step 5:

    # An f-string builds the prompt: it asks for the report, with finding ids for each sentence, and holds the points as JSON (json.dumps).
    prompt = ("Write the report. Give each sentence its finding ids.\n"
              f"<points>{json.dumps(points, ensure_ascii=False)}</points>")

    # We run the report-writer with run_subagent(client, REPORT_WRITER, prompt, REPORT) and return the report as data, with ids and no urls.
    return run_subagent(client, REPORT_WRITER, prompt, REPORT)


# We define with_sources(): it returns the report's lines with numbered sources, and one line that says what is wrong with its citations (-> tuple[list[str], str]).
def with_sources(report: dict, findings: dict[str, dict]) -> tuple[list[str], str]:
    # We start three names: sources keeps the urls in the order they are first cited, unknown the ids that are no finding, and unsourced counts the sentences without a source.
    sources, unknown, unsourced = [], [], 0

    # We start lines with the report's title as a Markdown heading (#).
    lines = [f"# {report['title']}"]

    # We go through the report's sections.
    for section in report["sections"]:
        # We append the section's heading as a "##" heading, after an empty line (\n).
        lines.append(f"\n## {section['heading']}")

        # We go through the sentences of the section.
        for item in section["sentences"]:
            #   Good practice: check every cited id in code and mark a sentence with no source or an unknown id in the text itself, so an unbacked sentence can't pass as fact.

            #   Bad practice: printing citations without checking each id against the findings: a sentence whose id leads nowhere looks just as sourced as one that is backed.

            # Step 6:

            # We take the url of each of the sentence's ids that is a finding, once each (dict.fromkeys drops repeats and keeps the order).
            urls = list(dict.fromkeys(findings[i]["url"] for i in item["finding_ids"] if i in findings))

            # We add to sources each url not in it yet, so its place is its number and a source cited twice keeps one number (the brackets are a short for loop).
            sources += [u for u in urls if u not in sources]

            # We keep in bad the ids that are no finding, to be marked [UNKNOWN: id] in the text.
            bad = [i for i in item["finding_ids"] if i not in findings]

            # The sentence gets its source numbers (the url's place in sources, plus 1), or [NO SOURCE] when none of its ids leads to a source (`or` gives it for an empty list).
            marks = [f"[{sources.index(u) + 1}]" for u in urls] or ["[NO SOURCE]"]

            # We append the sentence with its marks and an [UNKNOWN: id] for each id in bad.
            lines.append(f"{item['text']} " + "".join(marks + [f"[UNKNOWN: {i}]" for i in bad]))

            # We add the ids in bad to unknown.
            unknown += bad

            # A sentence without urls adds 1 to unsourced (`not urls` is True, which counts as 1).
            unsourced += not urls

    # We build names, a dict that gives each url its source name and published date, from the findings (the braces are a short for loop).
    names = {f["url"]: f"{f['source_name']}, {f['published']}" for f in findings.values()}

    # We add a "## Sources" heading, then each url with its number, its name and date, and the url itself on the next line (enumerate(sources, 1) counts from 1).
    lines += ["\n## Sources"] + [f"[{n}] {names[u]}\n    {u}" for n, u in enumerate(sources, 1)]

    # We return the lines, and a line that counts the sources, the sentences without one and the unknown ids.
    return lines, f"{len(sources)} sources, {unsourced} sentence(s) without one, {len(unknown)} unknown id(s)"
