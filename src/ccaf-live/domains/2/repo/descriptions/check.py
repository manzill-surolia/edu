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


def check_tool(tool: dict, names: set[str], call_tool) -> list[str]:
    # Step 4: Check the defined input/output contracts: run every description's example and compare.
    #
    #   A description is a promise, and the code under it can change: someone adds a field to what a tool returns, or renames a tool that another tool's NOT FOR still points at, and nobody notices that the text is now wrong. Claude would go on trusting a text that is no longer true, as the old name load_document in one NOT FOR shows in the run.
    #
    #   Good practice: Test tool descriptions in code on every change: run each one's example and compare what comes back with what it promises, because Claude believes the text.
    #   Bad practice: Changing a tool's code or name and leaving its description as it was: a NOT FOR that still names load_document sends Claude to a tool that is gone.
    #
    #   So the check reads the six parts of each description and calls the tool with its own EXAMPLE input, to see that what comes back is what RETURNS promises: check_tool(tool, names, call_tool) does it for one tool.
    # parts_of(tool["description"]) reads the labelled lines; a description without one of the six PARTS fails at once.
    parts = parts_of(tool["description"])
    if missing := [part for part in PARTS if part not in parts]:
        return [f"no {', '.join(missing)}"]
    # Every input field must be named in INPUT, so that Claude reads what form it takes.
    findings = [f"INPUT doesn't name {f}" for f in tool["input_schema"]["properties"] if not re.search(rf"\b{f}\b", parts["INPUT"])]
    # NOT FOR must send Claude on with "use <name>", and that name must be another tool of this set.
    sent_to = set(re.findall(r"\buse (\w+)", parts["NOT FOR"]))
    if not sent_to:
        findings.append("NOT FOR names no other tool")
    findings += [f"NOT FOR sends to {name}, which is not another tool here" for name in sorted(sent_to) if name not in names - {tool["name"]}]
    # The JSON after "->" in EXAMPLE goes to call_tool(name, args), the same code that Claude's own calls reach.
    try:
        result = call_tool(tool["name"], json.loads(parts["EXAMPLE"].rpartition("->")[2]))
        fields = json.loads(result["content"][0]["text"])
    except ValueError:
        return findings + ["EXAMPLE has no JSON input after ->"]
    # The example must work, and bring back exactly the fields that promised_fields(returns) reads from RETURNS.
    if result["isError"]:
        findings.append(f"EXAMPLE fails: {fields['error']}")
    elif set(fields) != promised_fields(parts["RETURNS"]):
        findings.append(f"RETURNS is not what comes back: {', '.join(sorted(set(fields) ^ promised_fields(parts['RETURNS'])))}")
    # A text longer than LONGEST (4096 characters) is a finding too: Claude Code cuts it.
    if len(tool["description"]) > LONGEST:
        findings.append(f"{len(tool['description'])} characters, more than {LONGEST}")
    return findings


def check_tools(tools: list[dict], call_tool) -> list[str]:
    """Every finding, in words. An empty list means that the descriptions passed."""
    names = {tool["name"] for tool in tools}
    return [f"{tool['name']}: {finding}" for tool in tools for finding in check_tool(tool, names, call_tool)]


def same_word(word: str, verb: str) -> bool:
    """analyzing and analysis count as analyze: they share all but its last two letters."""
    return len(commonprefix([word, verb])) >= max(4, len(verb) - 2) and len(word) >= len(verb) - 1


def pulls(system: str, tools: list[dict]) -> list[tuple[str, str]]:
    # Step 7: Automate reviewing system prompts for keyword-sensitive instructions.
    #
    #   A person who reads the prompt easily misses that one ordinary verb is also the start of a tool's name, and that one such word can override well-written tool descriptions. "Analyze", "analyzing" and "analysis" all point at analyze_document, as Step 6 showed.
    #
    #   Good practice: Let code scan the system prompt on every change for words that echo a tool's name, because a person reading the prompt seldom notices them.
    #   Bad practice: Relying on a reviewer's eye alone: "analyze", "analyzing" and "analysis" read as ordinary words, and the pull towards analyze_document slips through.
    #
    #   So code does the review on every change: pulls(system, tools) looks in the prompt for the first word of every tool's name, or a word that shares all but its last two letters with it.
    # A tool's full name is taken out first: whoever writes analyze_document means that tool.
    for tool in tools:
        system = re.sub(rf"\b{tool['name']}\b", "", system)
    # same_word(word, verb) compares every word of the prompt with the part of each tool's name before the first "_".
    pairs = []
    for word in re.findall(r"[a-z]+", system.lower()):
        for tool in tools:
            if same_word(word, tool["name"].split("_")[0]):
                pairs.append((word, tool["name"]))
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
