"""
C3.4 · Synthesis: opens the files with the full findings itself, and writes the report

Code writes its task from the manifest: the summaries, and where each file is. So synthesis isn't told what somebody
remembers to be open. What a domain has, or why it has nothing, stands under each section and comes from the manifest too.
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


def write_report(client, manifest: Manifest, log=quiet) -> dict[str, str]:
    """domain -> its section. The report is saved as report.md in the session folder too."""
    covered, opened = [d for d in manifest.domains if manifest.count(d)], {}
    if not covered:
        return save(manifest, {}, opened)
    outputs = {who: entry["compact_output"] for who, entry in manifest.outputs.items()}
    summaries = {who: output for who, output in outputs.items() if output["summary"]["total_findings"]}
    task = (f"Write a report on {manifest.topic}, one section for each of these domains: {', '.join(covered)}.\n"
            f"The summaries of the subagents:\n{json.dumps(summaries, ensure_ascii=False)}\n"
            "Read the full findings in the files at storage_location before you write.")
    needed = [summary["external_reference"]["storage_location"] for summary in summaries.values()]

    def call(name: str, args: dict) -> dict:
        # Step 8: The details go from the file to the one who needs them. Synthesis starts with an empty context, so
        # it has room for all findings, and the coordinator's context doesn't grow by a single one.
        try:
            opened[args.get("storage_location")] = findings = manifest.read_findings(args.get("storage_location"))
        except (OSError, ValueError) as problem:
            return {"isError": True, "error": str(problem)}
        return {"findings": findings}

    def unfinished() -> str:
        left = [location for location in needed if location not in opened]
        return f"Not read yet: {', '.join(left)}. Read them, then write the whole report." if left else ""

    done = run_subagent(client, "synthesis", task, tools=[READ_TOOL], call=call, schema=report_format(covered),
                        unfinished=unfinished)
    sections = done.reply.get("sections")
    sections = [s for s in sections if isinstance(s, dict)] if isinstance(sections, list) else []
    texts = {s["domain"]: str(s.get("text") or "") for s in sections if s.get("domain") in covered}
    shown = json.dumps([output["findings_compact"] for output in summaries.values()], ensure_ascii=False)
    everything = [finding for findings in opened.values() for finding in findings]
    log(f"[8] synthesis reads {len(opened)} files: {len(everything)} findings")
    log(f"[8]   {sum(json.dumps(f['claim'], ensure_ascii=False) in shown for f in everything)} of them were in the summaries")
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
