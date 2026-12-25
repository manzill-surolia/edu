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

# run_subagent(): runs one search subagent in a conversation of its own and returns what it brought back.
#   def run_subagent(...)  makes a function with this name; run_all() in
#                          coordinator/research.py runs it for each call
#   client                 the connection to the model
#   who: Definition        input: the subagent's file from .claude/agents/,
#                          "search-compliance": its prompt and its tools
#   prompt: str            input: the prompt the coordinator wrote: "Topic:
#                          ... Your domain: Regulatory compliance. ..."
#   -> Result              returns a Result: its findings, each with its
#                          source, or why it stopped (stopped)
def run_subagent(client, who: Definition, prompt: str) -> Result:
    # Step 4:

    # The conversation starts with one user message: the prompt the coordinator wrote, and nothing else.
    messages = [{"role": "user", "content": prompt}]

    # We build what goes with every request: the model, the definition's system prompt, its tools, and the shape of its last message.
    #   "system": who.prompt         the system prompt of the agent file
    #   [FOR[name] for name in ...]  the tool for each name the file
    #                                lists: WebSearch -> search_web
    #                                (a short for loop)
    #   "output_config": FINDINGS    asks for claims with their source ids
    request = {"model": MODEL, "max_tokens": 16000, "system": who.prompt,
               "tools": [FOR[name] for name in who.tools], "output_config": FINDINGS}

    # We count the searches that worked in searches, from 0.
    searches = 0

    # We keep the ids of the sources the subagent opened in opened, an empty set to start with.
    opened = set()

    # We go round at most MAX_ROUNDS times, a safety net only.
    for _ in range(MAX_ROUNDS):
        # We send the request and the messages so far to the model with client.messages.create().
        #   **request          lays the dict out as named arguments
        #   messages=messages  the whole conversation so far
        response = client.messages.create(**request, messages=messages)

        # We add the model's reply to the conversation, as the assistant's message.
        messages.append({"role": "assistant", "content": response.content})

        # If the model stopped for any reason other than a tool call (stop_reason "tool_use"), the loop ends.
        if response.stop_reason != "tool_use":
            break

        # results will hold one tool result for each tool call of this reply.
        results = []

        # We go through the blocks of the reply (response.content), in their order.
        for block in response.content:
            # If the block is not a tool call (its type is not "tool_use"), we skip it: continue goes on with the next block.
            if block.type != "tool_use":
                continue

            # call_tool() runs the tool with its input on the pretend library and says whether it failed.
            #   data, failed = ...  fills two names: the tool's answer, and
            #                       True when the call failed
            data, failed = call_tool(block.name, block.input)

            # as_result() wraps the data as a tool_result with the call's id and is_error, and we append it.
            results.append(as_result(block, data, failed))

            # A search_web call that didn't fail adds 1 to searches; any other call adds 0.
            #   block.name == "search_web"  True for a search
            #   and not failed              ... that worked; else the value
            #                               is False
            #   searches += ...             True counts as 1, False as 0
            searches += block.name == "search_web" and not failed

            # If a fetch_document call didn't fail, we add the source it opened (data["source_id"], "S-04") to opened.
            if block.name == "fetch_document" and not failed:
                opened.add(data["source_id"])

        # All the tool results go back in one user message.
        messages.append({"role": "user", "content": results})

    # If the model didn't end its turn ("end_turn"), there is no result, and we say why it stopped.
    if response.stop_reason != "end_turn":
        # If it still wanted a tool (stop_reason "tool_use"), the rounds ran out: we return a Result stopped by "round limit".
        if response.stop_reason == "tool_use":
            return Result(stopped="round limit")

        # Otherwise we return a Result stopped by the stop_reason itself, such as "max_tokens".
        return Result(stopped=response.stop_reason)

    # We start an empty list for the text blocks of the last reply.
    texts = []

    # We go through the blocks of the last reply, in their order.
    for block in response.content:
        # If the block is text (its type is "text"), we add its words (block.text) to texts.
        if block.type == "text":
            texts.append(block.text)

    # If there is a text block, the JSON is in the last one (texts[-1]), and last_text holds it.
    if texts:
        last_text = texts[-1]
    else:
        # If there is no text block, last_text is "", which read_result() turns into "no result in its last message".
        last_text = ""

    # read_result() checks the answer against the sources this subagent opened and its number of searches, and we return its Result.
    return read_result(last_text, opened, searches)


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
