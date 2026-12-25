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

# A Source is what a tool returned for one url: its title, date and text.
Source = dict

# Sources leads from a url to its Source: every source a subagent read.
Sources = dict[str, Source]

# A Finding is one claim with its source, in the format of SCHEMA_FILE.
Finding = dict

# Findings is a list of them, in the order of the hand-over.
Findings = list[Finding]


#   Good practice: have subagents return each claim as one structured record with its source url, excerpt and date, so the link between claim and source can't be lost on the way.

#   Bad practice: asking subagents for "a short summary" (prompts/before_the_fix.md): the sources blend into one sentence, and nobody can tell which source said what.

# finding_format(): reads the one format of a finding, and lets its domain field hold only this brief's domains.
#   def finding_format(...)  makes a function with this name; after() in
#                            coordinator/pipeline.py runs it
#   domains: list[str]       input: the brief's domains,
#                            ["enrollment", "trial data"]
#   -> dict                  returns the format, a JSON schema dict
def finding_format(domains: list[str]) -> dict:
    # Step 1:

    # We read .claude/schemas/structured_finding.json (SCHEMA_FILE) and turn its text into a dict.
    #   PROJECT / SCHEMA_FILE  the file's path inside the project
    #   .read_text(...)        the file's text
    #   json.loads(...)        that text as a dict
    schema = json.loads((PROJECT / SCHEMA_FILE).read_text(encoding="utf-8"))

    # The domain field may hold only this brief's domains (its "enum"), so a finding can't be filed under a domain nobody asked for.
    #   schema["properties"]["domain"]  the format of the domain field
    #   ["enum"] = list(domains)        its only values: a copy of domains
    schema["properties"]["domain"]["enum"] = list(domains)

    # We start an empty dict for the copy that we hand on.
    handed_on = {}

    # We go through the keys of the format and their values, in their order.
    for key, value in schema.items():
        # The copy leaves out the "$schema" key: it names the JSON Schema draft and is no part of the format.
        if key != "$schema":
            # Every other key goes into the copy with its value.
            handed_on[key] = value

    # We return the copy: the format without "$schema".
    return handed_on


def an_object(**fields: dict) -> dict:
    """A JSON schema for an object with exactly these fields."""
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


def hand_over(finding: dict) -> dict:
    """What a research subagent returns: a list of findings, each in this format."""
    return an_object(findings={"type": "array", "items": finding, "description": "Empty when nothing was found"})


# check(): keeps the findings of a hand-over that keep the contract, and says what is wrong with the others.
#   def check(...)    makes a function with this name; after() in
#                     coordinator/pipeline.py runs it on each hand-over
#   text: str         input: the hand-over, JSON: '{"findings": [...]}'
#   sources: Sources  input: what the tool returned, by url:
#                     "https://example.com/pilot" -> its title, date, text
#   finding: dict     input: the format of a finding, from finding_format()
#   -> tuple[...]     returns two lists: the findings kept, and the
#                     problems: ["finding 1: source_url doesn't fit. ..."]
def check(text: str, sources: Sources, finding: dict) -> tuple[Findings, list[str]]:
    # rows(text, "findings") reads the list called findings from the JSON text; it gives None when the text is prose or broken JSON.
    listed = rows(text, "findings")

    # If there is no such list, nothing is kept, and the one problem says what a hand-over must be.
    if listed is None:
        return [], ["no findings in it: a hand-over is JSON with a list called findings"]

    # kept will hold the good findings.
    kept = []

    # problems will hold what is wrong with the others.
    problems = []

    # We go through the entries, numbered from 1, each with single spaces in its texts.
    #   map(tidy, listed)    runs tidy() on every entry, one by one
    #   enumerate(..., 1)    numbers them: 1, 2, 3 ...
    #   for n, entry in ...  fills two names: the number and the entry
    for n, entry in enumerate(map(tidy, listed), 1):
        #   Good practice: check each finding against what the tool really returned, its url, title, date and quoted sentence, at hand-over, before any other step builds on it.

        #   Bad practice: accepting a quote because it looks right: the model can paraphrase a sentence or attach the wrong url, and the report then cites words no source wrote.

        # Step 3:

        # misfits() checks the entry against the format; only if it fits does untrue() compare it with the source the tool returned.
        #   misfits(entry, finding)  the fields that don't fit the format
        #   or untrue(...)           runs only when that list is empty
        wrong = misfits(entry, finding) or untrue(entry, sources)

        # Each problem names its finding by number, so the subagent knows which one to correct (the brackets are a short for loop).
        #   for problem in wrong  each problem of this entry
        #   f"finding {n}: ..."   "finding 2: source_url doesn't fit..."
        problems += [f"finding {n}: {problem}" for problem in wrong]

        # Only a finding without a problem is kept; one with a problem stays out, and its problems go back to the subagent that wrote it.
        if not wrong:
            kept += [entry]

    # We return the kept findings and the problems.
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
