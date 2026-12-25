"""
Synthesis: open the files of full findings, and write the report.

Code writes its task from the manifest: summaries, and each file's place.
  - So synthesis isn't told what somebody remembers to be open.
  - What a domain has, or why it has nothing, comes from the manifest.
"""

from __future__ import annotations

import json

from session.manifest import Manifest
from subagents.runner import quiet, run_subagent

READ_TOOL = {
    "name": "read_findings",
    "description": "Read all findings of one file. Use the storage_location of a summary.",
    "strict": True,
    "input_schema": {"type": "object", "properties": {"storage_location": {"type": "string"}},
                     "required": ["storage_location"], "additionalProperties": False},
}


def report_format(domains: list[str]) -> dict:
    """One text for each domain that has findings. Claude is not asked for a text about a domain that has none."""
    section = {"type": "object",
               "properties": {"text": {"type": "string", "description": "1-3 sentences"},
                              "domain": {"type": "string", "enum": domains}},
               "required": ["text", "domain"], "additionalProperties": False}
    return {"type": "object", "properties": {"sections": {"type": "array", "items": section}},
            "required": ["sections"], "additionalProperties": False}


# write_report(): synthesis opens the files of full findings and writes the report; report.md is saved in the session folder too.
#   def write_report(...)  makes a function with this name; main() in
#                          coordinator/research.py runs it at the end
#   client                 the connection to the model
#   manifest: Manifest     input: the session's record of who did what
#   log=quiet              where the log goes; quiet writes it nowhere
#   -> dict[str, str]      returns each domain -> its section:
#                          {"error correction": "A useful pricing ..."}
def write_report(client, manifest: Manifest, log=quiet) -> dict[str, str]:
    # We start an empty list for the domains with findings in the manifest.
    covered = []

    # We go through the session's domains in their order.
    for domain in manifest.domains:
        # If manifest.count(domain) finds any finding on it, the domain is covered.
        if manifest.count(domain):
            covered.append(domain)

    # opened will hold the files synthesis reads: each path -> its findings.
    opened = {}

    # If no domain has findings, save() writes the report with no texts at once.
    if not covered:
        return save(manifest, {}, opened)

    # outputs takes every subagent's summary (compact_output) from the manifest.
    #   {who: ... for ... in ...}  a new dict (the brackets are a short for
    #                              loop): "web-search-1" -> its summary
    outputs = {who: entry["compact_output"] for who, entry in manifest.outputs.items()}

    # We start an empty dict for the summaries with at least one finding.
    summaries = {}

    # We go through the subagents with their summaries, in their order.
    for who, output in outputs.items():
        # If its total_findings is not 0, we keep the summary under the subagent's name: a summary with nothing in it gives synthesis no file to read.
        if output["summary"]["total_findings"]:
            summaries[who] = output

    # The task names the topic and the covered domains, gives the summaries as JSON (json.dumps) and asks synthesis to read the files first.
    #   ', '.join(covered)          "portfolio optimization, risk ..."
    #   json.dumps(summaries, ...)  the summaries as one JSON text
    #   ( ... )                     three texts in a row make one text
    task = (f"Write a report on {manifest.topic}, one section for each of these domains: {', '.join(covered)}.\n"
            f"The summaries of the subagents:\n{json.dumps(summaries, ensure_ascii=False)}\n"
            "Read the full findings in the files at storage_location before you write.")

    # needed lists the file of every summary (its storage_location): the files synthesis has to read.
    #   [... for summary in ...]                    a new list (the brackets
    #                                               are a short for loop)
    #   ["external_reference"]["storage_location"]  the file's path in it
    needed = [summary["external_reference"]["storage_location"] for summary in summaries.values()]

    #   Good practice: let synthesis read the full findings from files with a tool, in its own conversation, and let that tool open only the files your record lists.

    #   Bad practice: routing every finding through the coordinator to synthesis: they stay in its context and are sent again with each of its later requests.

    # call(): runs synthesis's read_findings call.
    #   def call(...)  makes a function inside write_report();
    #                  run_subagent() runs it for each tool call
    #   name: str      input: the tool, "read_findings"
    #   args: dict     input: {"storage_location": "projects/...
    #                  /web-search-1_findings_full.json"}
    #   -> dict        returns {"findings": [...]}, or an error
    def call(name: str, args: dict) -> dict:
        # Step 8:

        # try reads the file; a wrong path jumps to except.
        try:
            # manifest.read_findings() reads all findings of the file at storage_location, but only a file the manifest names.
            findings = manifest.read_findings(args.get("storage_location"))

            # opened keeps them under the file's path, so we know which files synthesis has read.
            opened[args.get("storage_location")] = findings

        # A wrong path comes back as an error that lists the files there are, so synthesis can ask again.
        except (OSError, ValueError) as problem:
            return {"isError": True, "error": str(problem)}

        # All findings of the file go to synthesis only; the coordinator's context doesn't grow by one.
        return {"findings": findings}

    # unfinished(): says which files synthesis has not read yet when it wants to end; "" means none.
    #   def unfinished()  makes a function inside write_report();
    #                     run_subagent() runs it when synthesis ends
    #   -> str            returns "Not read yet: ... Read them, ..." or ""
    def unfinished() -> str:
        # We start an empty list for the needed files not read yet.
        left = []

        # We go through the needed files in their order.
        for location in needed:
            # If the file is not in opened, synthesis has not read it: we add it to left.
            if location not in opened:
                left.append(location)

        # If any are left, we return their names and ask synthesis to read them: a report written from summaries alone would miss the details.
        if left:
            return f"Not read yet: {', '.join(left)}. Read them, then write the whole report."

        # If none is left, we return an empty text: synthesis may end.
        return ""

    # run_subagent() runs synthesis with the task and READ_TOOL; call= runs its tool, and report_format(covered) asks for one text per covered domain.
    #   tools=[READ_TOOL]              the one tool it may ask for
    #   schema=report_format(covered)  the format of its last reply
    #   unfinished=unfinished          asked when it wants to end
    done = run_subagent(client, "synthesis", task, tools=[READ_TOOL], call=call, schema=report_format(covered),
                        unfinished=unfinished)

    # We take the sections of its last reply (None when there are none).
    sections = done.reply.get("sections")

    # If sections is a list, we keep only its items that are dicts: the model may send anything.
    if isinstance(sections, list):
        # We start an empty list for the sections that are dicts.
        dict_sections = []

        # We go through the sections in their order.
        for section in sections:
            # If the section is a dict, we keep it.
            if isinstance(section, dict):
                dict_sections.append(section)

        # sections is now only those.
        sections = dict_sections
    else:
        # If sections is not a list, there are none.
        sections = []

    # We start an empty dict: each covered domain -> its text.
    texts = {}

    # We go through the sections in their order.
    for section in sections:
        # Only a section on a covered domain counts; section.get gives None when it names none.
        if section.get("domain") in covered:
            # We take the section's domain.
            domain = section["domain"]

            # We take its text as a string; str(... or "") makes a missing text "".
            text = str(section.get("text") or "")

            # We keep the text under its domain; a later section on the same domain takes the place.
            texts[domain] = text

    # shown is the findings the coordinator saw in the summaries (findings_compact), as JSON text.
    #   [... for output in ...]  a new list (the brackets are a short for
    #                            loop): the findings_compact of each one
    #   json.dumps(..., ...)     all of it as one JSON text
    shown = json.dumps([output["findings_compact"] for output in summaries.values()], ensure_ascii=False)

    # We start an empty list for every finding of every file synthesis opened.
    everything = []

    # We go through the files synthesis opened, each with its findings.
    for findings in opened.values():
        # We go through the findings of this file, in their order.
        for finding in findings:
            # We add the finding to everything.
            everything.append(finding)

    # We log how many files synthesis read and how many findings they hold.
    log(f"[8] synthesis reads {len(opened)} files: {len(everything)} findings")

    # We start an empty list: True or False for each finding, whether its claim was in the summaries.
    in_summaries = []

    # We go through all the findings, in their order.
    for finding in everything:
        # json.dumps writes the claim as it stands in shown: in quotes, with its letters as they are (ensure_ascii=False).
        claim_as_json = json.dumps(finding['claim'], ensure_ascii=False)

        # We add True if that text is in shown, else False.
        in_summaries.append(claim_as_json in shown)

    # sum() counts the True ones (True counts 1, False 0).
    shown_count = sum(in_summaries)

    # We log how many of those findings' claims were also in the summaries: "[8]   12 of them were in the summaries".
    log(f"[8]   {shown_count} of them were in the summaries")

    # save() puts the state of each domain under its text and writes report.md; we return what it gives back.
    return save(manifest, texts, opened)


def save(manifest: Manifest, texts: dict[str, str], opened: dict[str, list]) -> dict[str, str]:
    """Put the state of each domain under its text, and keep the report with the sources in the session folder."""
    findings = [finding for location in manifest.locations() for finding in manifest.read_findings(location)]
    unread = [location for location in manifest.locations() if manifest.read_findings(location) and location not in opened]
    report, page = {}, [f"# {manifest.topic}"]
    for domain in manifest.domains:
        sources = {f["source_url"]: f"{f['title']}, {f['publication_date']}" for f in findings if f["domain"] == domain}
        if sources:
            state = f"({manifest.count(domain)} findings from {len(sources)} sources)"
            report[domain] = f"{texts.get(domain) or 'Synthesis wrote no text.'} {state}"
        else:
            looked = manifest.finished_by(domain)
            left = "" if domain in manifest.gaps() else " The research is not finished."
            report[domain] = f"No findings. {'Searched by ' + ' and '.join(looked) if looked else 'Nobody has searched'}.{left}"
        page += [f"\n## {domain}\n\n{report[domain]}\n", *(f"- {about}: {url}" for url, about in sources.items())]
    page += [f"\nNot read by synthesis: {', '.join(unread)}"] if unread else []
    (manifest.root / manifest.folder).mkdir(parents=True, exist_ok=True)
    (manifest.root / manifest.folder / "report.md").write_text("\n".join(page) + "\n", encoding="utf-8")
    return report
