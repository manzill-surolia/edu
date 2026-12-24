"""
The check: does a description keep its promises, does the prompt pull?

  python -m descriptions.check     checks the tools and prompt in use;
                                   exit code 1 if it finds something

It needs no Claude and no key, so it can run on every change.
  - It runs every tool's example; the result must match RETURNS.
  - It can't tell whether Claude picks well:
    descriptions/document_desk.py is for that.
"""

from __future__ import annotations

import json
import re
import sys
from os.path import commonprefix

PARTS = ("PURPOSE", "INPUT", "RETURNS", "USE WHEN", "NOT FOR", "EXAMPLE")
LONGEST = 4096  # characters; Claude Code cuts a longer description of an MCP tool that loads upfront


def parts_of(description: str) -> dict[str, str]:
    """{"PURPOSE": "Reads ...", "INPUT": ...}: the labelled lines of a description."""
    lines = (line.partition(": ") for line in description.splitlines())
    return {label: text.strip() for label, _, text in lines if label in PARTS and text.strip()}


def promised_fields(returns: str) -> set[str]:
    """The field names in RETURNS. What stands in brackets explains a field."""
    return {part.strip(" .") for part in re.sub(r"\([^)]*\)", "", returns).split(",")}


#   Good practice: Test tool descriptions in code on every change: run each one's example and compare what comes back with what it promises, because the model believes the text.

#   Bad practice: Changing a tool's code or name and leaving its description as it was: a NOT FOR that still names load_document sends the model to a tool that is gone.

# We define check_tool(): it tests one tool's description against its code and returns what is wrong, as a list of texts (-> list[str]).
def check_tool(tool: dict, names: set[str], call_tool) -> list[str]:
    # Step 4:

    # We split the description into its labelled parts with parts_of(), e.g. {"PURPOSE": "Reads ...", "INPUT": ...}.
    parts = parts_of(tool["description"])

    # If any of the six PARTS is missing (`:=` keeps the list in missing as it tests it), we return that one finding and stop.
    if missing := [part for part in PARTS if part not in parts]:
        return [f"no {', '.join(missing)}"]

    # We note every input field that INPUT doesn't name as a whole word (re.search with \b), so the model reads what form each one takes.
    findings = [f"INPUT doesn't name {f}" for f in tool["input_schema"]["properties"] if not re.search(rf"\b{f}\b", parts["INPUT"])]

    # We collect with re.findall every tool name that NOT FOR sends the model on to, written as "use <name>".
    sent_to = set(re.findall(r"\buse (\w+)", parts["NOT FOR"]))

    # If NOT FOR names no tool at all, we append that finding.
    if not sent_to:
        findings.append("NOT FOR names no other tool")

    # We add a finding for each name that is not another tool of this set (names minus this tool's own name).
    findings += [f"NOT FOR sends to {name}, which is not another tool here" for name in sorted(sent_to) if name not in names - {tool["name"]}]

    # We try the example: what follows "->" in EXAMPLE is read as JSON, and we read the result's text as JSON too.
    try:
        # We send the example's JSON (taken with rpartition("->")) to call_tool(), the same code the model's own calls reach.
        result = call_tool(tool["name"], json.loads(parts["EXAMPLE"].rpartition("->")[2]))

        # We read the fields that came back from the result's first text block with json.loads().
        fields = json.loads(result["content"][0]["text"])

    # If either text is not JSON, json.loads raises a ValueError, and we return the findings with "no JSON input" added.
    except ValueError:
        return findings + ["EXAMPLE has no JSON input after ->"]

    # If the example's call failed (isError), we note its error.
    if result["isError"]:
        findings.append(f"EXAMPLE fails: {fields['error']}")

    # Otherwise the fields must be exactly the ones promised_fields() reads from RETURNS; we list the ones on one side only (`^`).
    elif set(fields) != promised_fields(parts["RETURNS"]):
        findings.append(f"RETURNS is not what comes back: {', '.join(sorted(set(fields) ^ promised_fields(parts['RETURNS'])))}")

    # A text longer than LONGEST (4096 characters) is a finding too, because Claude Code cuts it.
    if len(tool["description"]) > LONGEST:
        findings.append(f"{len(tool['description'])} characters, more than {LONGEST}")

    # We return every finding; an empty list means the description keeps its promises.
    return findings


def check_tools(tools: list[dict], call_tool) -> list[str]:
    """Every finding, in words. An empty list means that the descriptions passed."""
    names = {tool["name"] for tool in tools}
    return [f"{tool['name']}: {finding}" for tool in tools for finding in check_tool(tool, names, call_tool)]


def same_word(word: str, verb: str) -> bool:
    """analyzing and analysis count as analyze: they share all but its last two letters."""
    return len(commonprefix([word, verb])) >= max(4, len(verb) - 2) and len(word) >= len(verb) - 1


#   Good practice: Let code scan the system prompt on every change for words that echo a tool's name, because a person reading the prompt seldom notices them.

#   Bad practice: Relying on a reviewer's eye alone: "analyze", "analyzing" and "analysis" read as ordinary words, and the pull towards analyze_document slips through.

# We define pulls(): it finds the words of the system prompt that echo a tool's name, as (word, tool name) pairs (-> list[tuple[str, str]]).
def pulls(system: str, tools: list[dict]) -> list[tuple[str, str]]:
    # Step 7:

    # We take every tool's full name out of the prompt with re.sub, because naming a tool on purpose is allowed.
    for tool in tools:
        system = re.sub(rf"\b{tool['name']}\b", "", system)

    # We start an empty list for the pairs we find.
    pairs = []

    # We go through every word of the prompt in small letters (re.findall of [a-z]+).
    for word in re.findall(r"[a-z]+", system.lower()):
        # For each word we try every tool.
        for tool in tools:
            # same_word() compares the word with the part of the tool's name before the first "_", e.g. analyze.
            if same_word(word, tool["name"].split("_")[0]):
                # A word that echoes it is kept, with the tool's name, by append.
                pairs.append((word, tool["name"]))

    # We return every pair found; an empty list means the prompt pulls towards no tool.
    return pairs


def main() -> None:
    from descriptions.contracts import TOOLS
    from descriptions.lookups import call_tool
    from descriptions.prompts import SYSTEM

    findings = check_tools(TOOLS, call_tool) + [f'the prompt says "{word}", which pulls towards {name}' for word, name in pulls(SYSTEM, TOOLS)]
    print(f"{len(TOOLS)} descriptions and the prompt of the document desk:", *(findings or ["no findings"]), sep="\n  ")
    sys.exit(1 if findings else 0)


if __name__ == "__main__":
    main()
