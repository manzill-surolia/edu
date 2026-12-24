"""
The loop that runs one search subagent, and what counts as a finding.

A subagent is a definition from .claude/agents/ plus one prompt.
  - It works in a conversation of its own.
  - It hands back findings, each with the source it came from.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from claude_env import MODEL
from prompts.files import Definition
from subagents.tools import FOR, as_result, call_tool, obj, string

MAX_ROUNDS = 10  # safety net only

# Structured output: the last message is JSON that matches this schema.
FINDINGS = {"format": {"type": "json_schema", "schema": obj(findings={
    "type": "array", "description": "One for each opened source that says something about the domain. Empty if there is none.",
    "items": obj(claim=string("What the source says, in one or two sentences"),
                 source_id=string("The opened source, for example S-01")),
})}}


@dataclass
class Result:
    """What one subagent brought back for its domain."""
    findings: list[dict] = field(default_factory=list)  # {"claim", "source_id"}
    stopped: str = ""  # why there is no result; empty when the subagent did its job

    @property
    def sources(self) -> list[str]:
        return sorted({f["source_id"] for f in self.findings})


def run_subagent(client, who: Definition, prompt: str) -> Result:
    # Step 4: Create Subagent Definitions, and start each subagent with its definition and one prompt, no history.
    #
    #   A search subagent such as search-clinical-operations does its own task well, but it sees neither the map nor the other subagents, so it can't notice a domain that was given to nobody.
    #
    #   Good practice: write each subagent's prompt so it stands alone, because a subagent never sees the coordinator's conversation: all it knows of the task is in its prompt.
    #   Bad practice: expecting a subagent to know the plan or what the others cover: it starts with an empty conversation, so only the coordinator can spot a domain given to nobody.
    #
    #   The fix is a definition file for each search subagent in .claude/agents/ (search-any-domain takes a domain no other one has), each run in a conversation that holds only the coordinator's prompt: run_subagent(client, who, prompt).
    # The only message is the prompt the coordinator wrote: subagents do not inherit the coordinator's conversation history automatically.
    messages = [{"role": "user", "content": prompt}]
    # who.prompt is the definition's system prompt, FOR[name] gives only the tools it lists, and FINDINGS asks for claims with their source ids.
    request = {"model": MODEL, "max_tokens": 16000, "system": who.prompt,
               "tools": [FOR[name] for name in who.tools], "output_config": FINDINGS}

    searches, opened = 0, set()
    for _ in range(MAX_ROUNDS):
        response = client.messages.create(**request, messages=messages)
        messages.append({"role": "assistant", "content": response.content})
        if response.stop_reason != "tool_use":
            break
        results = []
        for block in (b for b in response.content if b.type == "tool_use"):
            data, failed = call_tool(block.name, block.input)
            results.append(as_result(block, data, failed))
            searches += block.name == "search_web" and not failed
            opened |= {data["source_id"]} if block.name == "fetch_document" and not failed else set()
        messages.append({"role": "user", "content": results})

    if response.stop_reason != "end_turn":
        return Result(stopped="round limit" if response.stop_reason == "tool_use" else response.stop_reason)
    texts = [b.text for b in response.content if b.type == "text"]
    return read_result(texts[-1] if texts else "", opened, searches)  # the JSON is in the last text block


def read_result(answer: str, opened: set[str], searches: int) -> Result:
    """The last message, checked: a finding needs a claim, and a source that this subagent opened."""
    try:
        listed = json.loads(answer)["findings"]
        findings = [f for f in listed if f["claim"].strip() and f["source_id"] in opened]
    except (ValueError, KeyError, TypeError, AttributeError):
        return Result(stopped="no result in its last message")
    if not findings and listed:
        return Result(stopped="it named only sources that it had not opened")
    if not findings and not searches:
        return Result(stopped="it ended without a search")  # not the same as "nothing found"
    return Result(findings)
