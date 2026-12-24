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


# We define write_report(): synthesis opens the files of full findings and writes the report, as a dict of domain -> its section (-> dict[str, str]); report.md is saved in the session folder too.
def write_report(client, manifest: Manifest, log=quiet) -> dict[str, str]:
    # covered lists the domains with findings in the manifest (manifest.count); opened will hold the files synthesis reads.
    covered, opened = [d for d in manifest.domains if manifest.count(d)], {}

    # If no domain has findings, save() writes the report with no texts at once.
    if not covered:
        return save(manifest, {}, opened)

    # outputs takes every subagent's summary (compact_output) from the manifest.
    outputs = {who: entry["compact_output"] for who, entry in manifest.outputs.items()}

    # summaries keeps only those with at least one finding (total_findings).
    summaries = {who: output for who, output in outputs.items() if output["summary"]["total_findings"]}

    # The task names the topic and the covered domains, gives the summaries as JSON (json.dumps) and asks synthesis to read the files first.
    task = (f"Write a report on {manifest.topic}, one section for each of these domains: {', '.join(covered)}.\n"
            f"The summaries of the subagents:\n{json.dumps(summaries, ensure_ascii=False)}\n"
            "Read the full findings in the files at storage_location before you write.")

    # needed lists the file of every summary (its storage_location): the files synthesis has to read.
    needed = [summary["external_reference"]["storage_location"] for summary in summaries.values()]

    #   Good practice: let synthesis read the full findings from files with a tool, in its own conversation, and let that tool open only the files your record lists.

    #   Bad practice: routing every finding through the coordinator to synthesis: they stay in its context and are sent again with each of its later requests.

    # We define call(): it runs synthesis's read_findings call and returns the tool's result as a dict (-> dict).
    def call(name: str, args: dict) -> dict:
        # Step 8:

        # try reads the file; a wrong path jumps to except.
        try:
            # manifest.read_findings() reads all findings of the file, but only a file the manifest names; opened keeps them under its path.
            opened[args.get("storage_location")] = findings = manifest.read_findings(args.get("storage_location"))

        # A wrong path comes back as an error that lists the files there are, so synthesis can ask again.
        except (OSError, ValueError) as problem:
            return {"isError": True, "error": str(problem)}

        # All findings of the file go to synthesis only; the coordinator's context doesn't grow by one.
        return {"findings": findings}

    # We define unfinished(): it says which files synthesis has not read yet when it wants to end, as text (-> str); "" means none.
    def unfinished() -> str:
        # left lists the needed files that are not in opened.
        left = [location for location in needed if location not in opened]

        # If any are left, we name them and ask synthesis to read them; otherwise an empty text.
        return f"Not read yet: {', '.join(left)}. Read them, then write the whole report." if left else ""

    # run_subagent() runs synthesis with the task and READ_TOOL; call= runs its tool, and report_format(covered) asks for one text per covered domain.
    done = run_subagent(client, "synthesis", task, tools=[READ_TOOL], call=call, schema=report_format(covered),
                        unfinished=unfinished)

    # We take the sections of its last reply.
    sections = done.reply.get("sections")

    # We keep only the sections that are dicts; if sections is not a list, there are none.
    sections = [s for s in sections if isinstance(s, dict)] if isinstance(sections, list) else []

    # texts maps each covered domain to its text, as a string ("" when it has none).
    texts = {s["domain"]: str(s.get("text") or "") for s in sections if s.get("domain") in covered}

    # shown is the findings the coordinator saw in the summaries (findings_compact), as JSON text.
    shown = json.dumps([output["findings_compact"] for output in summaries.values()], ensure_ascii=False)

    # everything lists every finding of every file synthesis opened (the brackets are a short for loop).
    everything = [finding for findings in opened.values() for finding in findings]

    # We log how many files synthesis read and how many findings they hold.
    log(f"[8] synthesis reads {len(opened)} files: {len(everything)} findings")

    # We log how many of those findings' claims were also in the summaries (each claim found in shown counts 1).
    log(f"[8]   {sum(json.dumps(f['claim'], ensure_ascii=False) in shown for f in everything)} of them were in the summaries")

    # save() puts the state of each domain under its text and writes report.md.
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
