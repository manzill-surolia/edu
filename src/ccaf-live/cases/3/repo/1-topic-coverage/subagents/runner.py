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


#   Good practice: write each subagent's prompt so it stands alone, because a subagent never sees the coordinator's conversation: all it knows of the task is in its prompt.

#   Bad practice: expecting a subagent to know the plan or what the others cover: it starts with an empty conversation, so only the coordinator can spot a domain given to nobody.

# We define run_subagent(): it runs one search subagent in a conversation of its own and returns what it brought back as a Result (-> Result).
def run_subagent(client, who: Definition, prompt: str) -> Result:
    # Step 4:

    # The conversation starts with one user message: the prompt the coordinator wrote, and nothing else.
    messages = [{"role": "user", "content": prompt}]

    # who.prompt is the definition's system prompt, FOR[name] gives only the tools it lists, and FINDINGS (output_config) asks for claims with their source ids.
    request = {"model": MODEL, "max_tokens": 16000, "system": who.prompt,
               "tools": [FOR[name] for name in who.tools], "output_config": FINDINGS}

    # We count the searches that worked (searches) and keep the ids of the sources the subagent opened (opened, a set).
    searches, opened = 0, set()

    # We go round at most MAX_ROUNDS times, a safety net only.
    for _ in range(MAX_ROUNDS):
        # We send the request and the messages so far to the model with client.messages.create() (`**` passes the dict as named arguments).
        response = client.messages.create(**request, messages=messages)

        # We add the model's reply to the conversation, as the assistant's message.
        messages.append({"role": "assistant", "content": response.content})

        # If the model stopped for any reason other than a tool call (stop_reason "tool_use"), the loop ends.
        if response.stop_reason != "tool_use":
            break

        # results will hold one tool result for each tool call of this reply.
        results = []

        # We go through the tool_use blocks of the reply (the brackets are a short for loop).
        for block in (b for b in response.content if b.type == "tool_use"):
            # call_tool() runs the tool with its input on the pretend library and says whether it failed.
            data, failed = call_tool(block.name, block.input)

            # as_result() wraps the data as a tool_result with the call's id and is_error, and we append it.
            results.append(as_result(block, data, failed))

            # A search_web call that didn't fail adds 1 to searches (True counts as 1).
            searches += block.name == "search_web" and not failed

            # A fetch_document call that didn't fail adds its source_id to opened (`|=` joins two sets).
            opened |= {data["source_id"]} if block.name == "fetch_document" and not failed else set()

        # All the tool results go back in one user message.
        messages.append({"role": "user", "content": results})

    # If the model didn't end its turn ("end_turn"), there is no result: we say why it stopped, "round limit" when it still wanted a tool.
    if response.stop_reason != "end_turn":
        return Result(stopped="round limit" if response.stop_reason == "tool_use" else response.stop_reason)

    # We collect the text blocks of the last reply (the brackets are a short for loop).
    texts = [b.text for b in response.content if b.type == "text"]

    # The JSON is in the last text block (texts[-1]); read_result() checks it against the sources this subagent opened and its number of searches.
    return read_result(texts[-1] if texts else "", opened, searches)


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
