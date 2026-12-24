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
    # Step 4: Check that every description is true, by running its example.
    #   Why: so the text and the code can't drift apart unseen.
    #   - Every part is there, and NOT FOR sends to tools that exist.
    #   - The example must work and return exactly the fields RETURNS promises.
    parts = parts_of(tool["description"])
    if missing := [part for part in PARTS if part not in parts]:
        return [f"no {', '.join(missing)}"]
    findings = [f"INPUT doesn't name {f}" for f in tool["input_schema"]["properties"] if not re.search(rf"\b{f}\b", parts["INPUT"])]
    sent_to = set(re.findall(r"\buse (\w+)", parts["NOT FOR"]))
    if not sent_to:
        findings.append("NOT FOR names no other tool")
    findings += [f"NOT FOR sends to {name}, which is not another tool here" for name in sorted(sent_to) if name not in names - {tool["name"]}]
    try:
        result = call_tool(tool["name"], json.loads(parts["EXAMPLE"].rpartition("->")[2]))
        fields = json.loads(result["content"][0]["text"])
    except ValueError:
        return findings + ["EXAMPLE has no JSON input after ->"]
    if result["isError"]:
        findings.append(f"EXAMPLE fails: {fields['error']}")
    elif set(fields) != promised_fields(parts["RETURNS"]):
        findings.append(f"RETURNS is not what comes back: {', '.join(sorted(set(fields) ^ promised_fields(parts['RETURNS'])))}")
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
    # Step 7: Look for the first word of every tool name in the prompt.
    #   Why: that word says what to do, so it reads like an order to use the tool.
    #   - A tool's full name doesn't count: whoever writes it means the tool.
    for tool in tools:
        system = re.sub(rf"\b{tool['name']}\b", "", system)
    return [(word, tool["name"]) for word in re.findall(r"[a-z]+", system.lower()) for tool in tools
            if same_word(word, tool["name"].split("_")[0])]


def main() -> None:
    from descriptions.contracts import TOOLS
    from descriptions.lookups import call_tool
    from descriptions.prompts import SYSTEM

    findings = check_tools(TOOLS, call_tool) + [f'the prompt says "{word}", which pulls towards {name}' for word, name in pulls(SYSTEM, TOOLS)]
    print(f"{len(TOOLS)} descriptions and the prompt of the document desk:", *(findings or ["no findings"]), sep="\n  ")
    sys.exit(1 if findings else 0)


if __name__ == "__main__":
    main()
