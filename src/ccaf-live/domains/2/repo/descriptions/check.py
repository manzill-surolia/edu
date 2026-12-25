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

# Names for the types below, from the inside out.
# One pull: a word of the prompt and the tool it echoes, ("analyze", "analyze_document").
Pull = tuple[str, str]

# Several pulls, in a list.
Pulls = list[Pull]


def parts_of(description: str) -> dict[str, str]:
    """{"PURPOSE": "Reads ...", "INPUT": ...}: the labelled lines of a description."""
    lines = (line.partition(": ") for line in description.splitlines())
    return {label: text.strip() for label, _, text in lines if label in PARTS and text.strip()}


def promised_fields(returns: str) -> set[str]:
    """The field names in RETURNS. What stands in brackets explains a field."""
    return {part.strip(" .") for part in re.sub(r"\([^)]*\)", "", returns).split(",")}


#   Good practice: Test tool descriptions in code on every change: run each one's example and compare what comes back with what it promises, because the model believes the text.

#   Bad practice: Changing a tool's code or name and leaving its description as it was: a NOT FOR that still names load_document sends the model to a tool that is gone.

# check_tool(): tests one tool's description against the tool's code.
#   def check_tool(...)  makes a function with this name
#   tool: dict           input: one tool, a dict with its "name",
#                        "description" and "input_schema"
#   names: set[str]      input: the names of all the tools in its set
#   call_tool            input: the function that runs a tool
#   -> list[str]         returns what is wrong, as a list of texts;
#                        an empty list when nothing is
def check_tool(tool: dict, names: set[str], call_tool) -> list[str]:
    # Step 4:

    # We split the description into its labelled parts with parts_of(), e.g. {"PURPOSE": "Reads ...", "INPUT": ...}.
    parts = parts_of(tool["description"])

    # We start an empty list, missing, for the labels that the description lacks.
    missing = []

    # We go through the six labels of PARTS, "PURPOSE" first.
    for part in PARTS:
        # If the description has no part with this label, we append the label to missing.
        if part not in parts:
            missing.append(part)

    # All six parts must be there: if one is missing, we return that one finding and stop (a guard clause).
    #   if missing          true when the list has anything in it
    #   ', '.join(missing)  the labels as one text: "NOT FOR, EXAMPLE"
    #   return [f"no ..."]  a list with one finding, and we stop here
    if missing:
        return [f"no {', '.join(missing)}"]

    # We start an empty list, findings, for what is wrong.
    findings = []

    # We go through the names of the input fields in the tool's input schema.
    #   tool["input_schema"]  the schema of the tool's input
    #   ["properties"]        its fields, by name: "policy_id", "cover"
    #   for field in ...      takes the names one at a time
    for field in tool["input_schema"]["properties"]:
        # If re.search() doesn't find the field's name as a whole word in the INPUT line, we append a finding for it.
        #   rf"\b{field}\b"  the field's name as a whole word
        #   re.search(...)   looks for it in the INPUT line
        #   if not ...       true when it is not found there
        if not re.search(rf"\b{field}\b", parts["INPUT"]):
            findings.append(f"INPUT doesn't name {field}")

    # The tools that NOT FOR sends the model on to, each name once.
    #   r"\buse (\w+)"   the word "use", then a name; only the name is kept
    #   re.findall(...)  every such name in the NOT FOR line, as a list
    #   set(...)         a set of them: {"analyze_document", ...}
    sent_to = set(re.findall(r"\buse (\w+)", parts["NOT FOR"]))

    # If NOT FOR names no tool at all, we append that finding.
    if not sent_to:
        findings.append("NOT FOR names no other tool")

    # We go through the names that NOT FOR sends to, in a-z order (sorted() makes a sorted list of them).
    for name in sorted(sent_to):
        # We make the set of the other tools' names: all the names but this tool's own (- takes one set away from another).
        other_tools = names - {tool["name"]}

        # If the name is not another tool of this set, we append a finding for it.
        if name not in other_tools:
            findings.append(f"NOT FOR sends to {name}, which is not another tool here")

    # We try the example: what follows "->" in EXAMPLE is read as JSON, and we read the result's text as JSON too.
    try:
        # We cut the EXAMPLE line at its last "->" and keep what follows: the example's input, as text.
        #   parts["EXAMPLE"]   the line: "What is DOC-35 about?" -> {...}
        #   .rpartition("->")  cuts it into three parts at the last "->"
        #   [2]                the third part: '{"document_id": "DOC-35"}'
        example_text = parts["EXAMPLE"].rpartition("->")[2]

        # json.loads() reads that text as a dict: {"document_id": "DOC-35"}.
        example_input = json.loads(example_text)

        # We run the tool with the example's input through call_tool(), the way a call from the model runs it; it gives back a result.
        result = call_tool(tool["name"], example_input)

        # We read the fields that came back, as a dict.
        #   result["content"][0]  the first block of the result
        #   ["text"]              its text: '{"document_id": ...}'
        #   json.loads(...)       reads that text as a dict
        fields = json.loads(result["content"][0]["text"])

    # If either text is not JSON, json.loads raises a ValueError, and we return the findings with "no JSON input" added.
    except ValueError:
        return findings + ["EXAMPLE has no JSON input after ->"]

    # If the example's call failed (isError), we note its error.
    if result["isError"]:
        findings.append(f"EXAMPLE fails: {fields['error']}")

    # Otherwise the fields that came back must be exactly the ones that RETURNS promises.
    #   set(fields)           the names of the fields that came back
    #   promised_fields(...)  the names that the RETURNS line lists
    #   !=                    true when the two sets are not the same
    elif set(fields) != promised_fields(parts["RETURNS"]):
        # We make the set of the names of the fields that came back, with set().
        came_back = set(fields)

        # We read the names that the RETURNS line lists, with promised_fields().
        promised = promised_fields(parts["RETURNS"])

        # We keep the names that are in only one of the two sets, with ^: a field that came back unpromised, or one promised that is missing.
        mismatched = came_back ^ promised

        # sorted() gives those names as a list, in a-z order.
        mismatched_in_order = sorted(mismatched)

        # ", ".join() puts the names together into one text, ", " between them.
        mismatched_text = ", ".join(mismatched_in_order)

        # We append the finding, with those names in it.
        findings.append(f"RETURNS is not what comes back: {mismatched_text}")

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

# pulls(): finds the words of the system prompt that echo a tool's name.
#   def pulls(...)     makes a function with this name
#   system: str        input: the text of the system prompt
#   tools: list[dict]  input: the tools, each a dict with a "name"
#   -> Pulls           returns a list of pairs, a word and the tool
#                      it echoes: [("analyze", "analyze_document")]
def pulls(system: str, tools: list[dict]) -> Pulls:
    # Step 7:

    # We take every tool's full name out of the prompt, because naming a tool on purpose is allowed.
    #   for tool in tools        goes through the tools
    #   rf"\b{tool['name']}\b"   the tool's name as a whole word
    #   re.sub(..., "", system)  the prompt with nothing ("") in its place
    #   system = ...             system is now the prompt without the name
    for tool in tools:
        system = re.sub(rf"\b{tool['name']}\b", "", system)

    # We start an empty list for the pairs we find.
    pairs = []

    # We go through every word of the prompt, in small letters.
    #   system.lower()   the prompt with every letter small
    #   r"[a-z]+"        one word: the letters a to z, one or more of them
    #   re.findall(...)  all the words, as a list
    #   for word in ...  takes them one at a time
    for word in re.findall(r"[a-z]+", system.lower()):
        # For each word we try every tool.
        for tool in tools:
            # We test if the word echoes the first part of the tool's name.
            #   tool["name"].split("_")  cuts the name at each "_":
            #                            ["analyze", "document"]
            #   [0]                      the first piece: "analyze"
            #   same_word(word, ...)     True for a word that reads like
            #                            it, such as "analyzing"
            if same_word(word, tool["name"].split("_")[0]):
                # A word that echoes it is kept, with the tool's name, by append.
                #   (word, tool["name"])  a pair, such as
                #                         ("analyze", "analyze_document")
                #   pairs.append(...)     adds the pair at the list's end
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
