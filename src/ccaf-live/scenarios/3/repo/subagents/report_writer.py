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

# Names for the types below, from the inside out.
# One finding: its claim, url, source name and date ("published").
Finding = dict

# The findings by their ids: {"F1": {...}, "F2": {...}}.
FindingsById = dict[str, Finding]

# The report as lines of Markdown: ["# Cutting summer heat in cities", ...].
ReportLines = list[str]

# What with_sources() gives back: the lines, then one line on the citations.
CitedReport = tuple[ReportLines, str]


#   Good practice: have the model cite short ids for its sources and never retype urls, so code can check each id and add the real source itself.

#   Bad practice: asking the writer to paste urls into its text and publishing them unchecked: a model can garble or invent a url, and nothing shows it until a reader clicks.

# write_report(): asks the report-writer subagent for the report as data, each sentence with its finding ids and no urls.
#   def write_report(...)  makes a function with this name; publish() in
#                          coordinator/pipeline.py runs it
#   client                 the connection to the model
#   points: list[dict]     input: the points of the synthesis, each with
#                          its ids: {"text": "Reflective roofs cool top
#                          floors by 2.1 °C.", "finding_ids": ["F3"]}
#   -> dict                returns the report: its title and sections
def write_report(client, points: list[dict]) -> dict:
    # Step 5:

    # We build the prompt: it asks for the report, with finding ids for each sentence, and holds the points as JSON.
    #   ("..." f"...")           two texts in brackets, glued into one
    #   \n                       a new line between them
    #   json.dumps(points, ...)  the points written as JSON text
    #   ensure_ascii=False       keeps "°C" as it is, not as "\u00b0C"
    prompt = ("Write the report. Give each sentence its finding ids.\n"
              f"<points>{json.dumps(points, ensure_ascii=False)}</points>")

    # We run the report-writer with run_subagent(client, REPORT_WRITER, prompt, REPORT) and return the report as data, with ids and no urls.
    return run_subagent(client, REPORT_WRITER, prompt, REPORT)


# with_sources(): writes the report as lines with numbered sources, and one line that says what is wrong with its citations.
#   def with_sources(...)   makes a function with this name; publish() in
#                           coordinator/pipeline.py and the tests run it
#   report: dict            input: the report from write_report(): its
#                           title, and sections of sentences with ids
#   findings: FindingsById  input: each finding by its id: "F1" -> {...}
#   -> CitedReport          returns the lines, then a line such as "1
#                           sources, 1 sentence(s) without one, 1
#                           unknown id(s)"
def with_sources(report: dict, findings: FindingsById) -> CitedReport:
    # We start sources, an empty list that keeps the urls in the order they are first cited.
    sources = []

    # We start unknown, an empty list for the ids that are no finding.
    unknown = []

    # We start unsourced at 0: it counts the sentences without a source.
    unsourced = 0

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

            # We start an empty list, cited_urls, for the url of each of the sentence's ids that is a finding.
            cited_urls = []

            # We go through the sentence's ids, in their order: ["F1", "F2"].
            for finding_id in item["finding_ids"]:
                # If the id is a finding, we append that finding's url; an id that is no finding is left out here.
                if finding_id in findings:
                    cited_urls.append(findings[finding_id]["url"])

            # We keep each url once, in the order it came.
            #   dict.fromkeys(cited_urls)  each url once, as a dict's key
            #   list(...)                  those keys as a list, in order
            urls = list(dict.fromkeys(cited_urls))

            # We go through those urls, to give each one a number.
            for url in urls:
                # If the url is not in sources yet, we append it, so its place is its number and a source cited twice keeps one number.
                if url not in sources:
                    sources.append(url)

            # We start an empty list, bad, for the ids that are no finding, to be marked [UNKNOWN: id] in the text.
            bad = []

            # We go through the sentence's ids again, in their order.
            for finding_id in item["finding_ids"]:
                # If the id is no finding, we append it to bad.
                if finding_id not in findings:
                    bad.append(finding_id)

            # The sentence gets its source numbers, or [NO SOURCE] when none of its ids leads to a source.
            #   [f"[{...}]" for u in urls]  a mark for each url: "[1]"
            #   sources.index(u) + 1        the url's place in sources,
            #                               counted from 1
            #   or ["[NO SOURCE]"]          this list when there is no mark
            marks = [f"[{sources.index(u) + 1}]" for u in urls] or ["[NO SOURCE]"]

            # We append the sentence with its marks after it: "Trees help. [1][UNKNOWN: F9]".
            #   f"{item['text']} "                the sentence and a space
            #   [f"[UNKNOWN: {i}]" for i in bad]  a mark for each bad id
            #   marks + [...]                     the two lists as one
            #   "".join(...)                      the marks as one text
            lines.append(f"{item['text']} " + "".join(marks + [f"[UNKNOWN: {i}]" for i in bad]))

            # We add the ids in bad to unknown.
            unknown += bad

            # A sentence without urls adds 1 to unsourced.
            #   not urls  True when urls is empty, else False
            #   += True   adds 1; += False adds 0
            unsourced += not urls

    # We build names, a dict that gives each url its source name and published date, from the findings.
    #   {... for f in findings.values()}  a short for loop in braces:
    #                                     one entry for each finding
    #   f["url"]: ...                     the key: the finding's url
    #   f"{...}, {...}"                   the value: "Eastvale Housing
    #                                     Office, 2024-10-20"
    names = {f["url"]: f"{f['source_name']}, {f['published']}" for f in findings.values()}

    # We add a "## Sources" heading, then each url with its number, its name and date, and the url itself on the next line.
    #   ["\n## Sources"]        the heading, after an empty line
    #   enumerate(sources, 1)   each url with its number, from 1
    #   [... for n, u in ...]   a short for loop: n the number, u the url
    #   f"[{n}] {names[u]}..."  "[1] name, date", then the url under it
    #   [...] + [...]           the two lists as one
    #   lines += ...            adds them at the end of lines
    lines += ["\n## Sources"] + [f"[{n}] {names[u]}\n    {u}" for n, u in enumerate(sources, 1)]

    # We return the lines, and a line that counts the sources, the sentences without one and the unknown ids.
    return lines, f"{len(sources)} sources, {unsourced} sentence(s) without one, {len(unknown)} unknown id(s)"
