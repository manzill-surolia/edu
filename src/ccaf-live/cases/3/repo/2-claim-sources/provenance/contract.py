"""
The format of a finding, and its check against the source.

The format has a file of its own: .claude/schemas/structured_finding.json.
Three readers share it:
  - this check;
  - Claude, as the format of its reply;
  - Claude Code, as CLAUDE.md imports it.
"""

from __future__ import annotations

import json
import re

from jsonschema import Draft7Validator, FormatChecker

from prompts.files import PROJECT

SCHEMA_FILE = ".claude/schemas/structured_finding.json"
COPIED = {"source_document_name": "title", "publication_date": "published"}  # field -> what the tool returned


def finding_format(domains: list[str]) -> dict:
    # Step 1: Define Structured Finding Format: one record that holds a claim and its source together.
    #
    #   Before the fix, web search handed over "studies and vendors agree that blockchain speeds up enrollment a lot", and in that sentence the journal, the start-up's advert and their dates were gone for good; structured claim-source mappings keep them together.
    #
    #   Good practice: have subagents return each claim as one structured record with its source url, excerpt and date, so the link between claim and source can't be lost on the way.
    #   Bad practice: asking subagents for "a short summary" (prompts/before_the_fix.md): the sources blend into one sentence, and nobody can tell which source said what.
    #
    #   The fix is one format for every subagent's findings, .claude/schemas/structured_finding.json, where claim, evidence_excerpt, source_url and publication_date are fields of one record: finding_format(domains) loads it.
    # The schema file is shared: this code checks with it, Claude replies in it, and CLAUDE.md imports it for Claude Code.
    schema = json.loads((PROJECT / SCHEMA_FILE).read_text(encoding="utf-8"))
    # The domain field may hold only this brief's domains, so a finding can't be filed under a domain nobody asked for.
    schema["properties"]["domain"]["enum"] = list(domains)
    # The copy handed on leaves out the "$schema" key, which names the JSON Schema draft and is no part of the format.
    return {key: value for key, value in schema.items() if key != "$schema"}


def an_object(**fields: dict) -> dict:
    """A JSON schema for an object with exactly these fields."""
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


def hand_over(finding: dict) -> dict:
    """What a research subagent returns: a list of findings, each in this format."""
    return an_object(findings={"type": "array", "items": finding, "description": "Empty when nothing was found"})


def check(text: str, sources: dict[str, dict], finding: dict) -> tuple[list[dict], list[str]]:
    """The findings of a hand-over that keep the contract, and what is wrong with the others."""
    listed = rows(text, "findings")
    if listed is None:
        return [], ["no findings in it: a hand-over is JSON with a list called findings"]
    kept, problems = [], []
    for n, entry in enumerate(map(tidy, listed), 1):
        # Step 3: Verify source_url is accessible and correct: check every finding against its source when it is handed over.
        #
        #   In the scripted run, web search quoted a sentence that is not in its page word for word and gave a source_url that doesn't fit; if that finding went on, the report would cite words that no source wrote.
        #
        #   Good practice: check each finding against what the tool really returned, its url, title, date and quoted sentence, at hand-over, before any other step builds on it.
        #   Bad practice: accepting a quote because it looks right: Claude can paraphrase a sentence or attach the wrong url, and the report then cites words no source wrote.
        #
        #   The fix checks each finding at hand-over, its format first and then its source: a url it read, that source's own title and date, and one of its sentences: check(text, sources, finding).
        # misfits(entry, finding) checks the fields against the schema; only when they fit does untrue(entry, sources) compare them with what the tool returned.
        wrong = misfits(entry, finding) or untrue(entry, sources)
        # Each problem names its finding by number, so the subagent knows which one to correct.
        problems += [f"finding {n}: {problem}" for problem in wrong]
        # Only a finding without a problem is kept; the problems go back to the subagent that wrote it.
        kept += [] if wrong else [entry]
    return kept, problems


def misfits(entry: object, schema: dict) -> list[str]:
    """Where an entry doesn't fit its format, field by field, in words that its writer can act on."""
    if not isinstance(entry, dict):
        return ["not an object with fields"]
    fields = schema["properties"]
    errors = Draft7Validator(schema, format_checker=FormatChecker()).iter_errors(entry)
    bad = {error.path[0] for error in errors if error.path}
    return ([f"{name} is missing" for name in schema["required"] if name not in entry]
            + [f"{name} doesn't fit. {fields[name]['description']}" for name in fields if name in bad]
            + [f"{name} is not a field of the format" for name in entry if name not in fields])


def untrue(entry: dict, sources: dict[str, dict]) -> list[str]:
    """What a finding says about its source, compared with what the tool returned."""
    source = sources.get(entry["source_url"])
    if source is None:
        return [f"{entry['source_url']} is no source that you read"]
    problems = [f"{field} is not the source's: {json.dumps(source[key], ensure_ascii=False)}"
                for field, key in COPIED.items() if entry[field] != source[key]]
    if not quoted(entry["evidence_excerpt"], plain(source["text"])):
        problems.append("evidence_excerpt is not a sentence of the source, word for word")
    if extra := numbers(entry["claim"]) - numbers(entry["evidence_excerpt"]):
        problems.append(f"the claim has a number that its excerpt doesn't have: {', '.join(sorted(extra))}. Leave it out, "
                        "or quote the sentence that has it")
    return problems


def quoted(excerpt: str, text: str) -> bool:
    """Is the excerpt in the text word for word, from the start of a sentence to its end? Half a sentence could leave
    out the part that matters: "only if ..."."""
    whole = rf"(?:^|[.!?:] ){re.escape(excerpt)}(?= |$)"  # the colon: after a page number, "p. 42: ..."
    return excerpt.endswith((".", "!", "?")) and bool(re.search(whole, text))


def rows(text: str, key: str) -> list | None:
    """The list under `key` in a JSON text. None when the text is prose, broken JSON or something else."""
    try:
        listed = json.loads(text)[key]
    except (ValueError, KeyError, TypeError):
        return None
    return listed if isinstance(listed, list) else None


def plain(value: str) -> str:
    return " ".join(value.split())


def tidy(entry: object) -> object:
    """The same entry with single spaces in its texts, so a field of blanks counts as empty."""
    return {k: plain(v) if isinstance(v, str) else v for k, v in entry.items()} if isinstance(entry, dict) else entry


def numbers(text: str) -> set[str]:
    return set(re.findall(r"\d+(?:[.,]\d+)*", text))
