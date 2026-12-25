"""
The loop that runs one subagent, in a conversation of its own.

It starts from the coordinator's prompt alone, with its own tools.
  - Only its final message goes back to the coordinator.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from claude_env import MODEL
from tools.scoped import TOOLBOX, definitions, run_tool

MAX_ROUNDS = 10  # safety net only; a subagent normally stops at end_turn


@dataclass(frozen=True)
class Subagent:
    """The fields of a file in .claude/agents/. The Agent SDK's AgentDefinition has them too, except the name."""
    name: str
    description: str  # when the coordinator should use it
    prompt: str  # its system prompt
    tools: list[str]  # all it can use


class AgentStopped(Exception):
    """The subagent ended without an answer: max_tokens, refusal, schema_enforcement_failed or too many rounds."""


def quiet(line: str) -> None:
    """The default log: say nothing."""


#   Good practice: start each subagent as a new conversation whose first message is its task, because the API keeps no memory: a subagent knows only the messages you send it.

#   Bad practice: expecting a subagent to remember earlier calls or share memory with other subagents: each one knows only the messages in its own request.

# run_subagent(): runs one subagent in a conversation of its own and returns only its last message: data when output is a JSON format, else text.
#   def run_subagent(...)  makes a function with this name; delegate() in
#                          coordinator/loop.py and the pipeline run it
#   client                 the connection to the model
#   who: Subagent          input: the subagent to run, such as WEB_SEARCH
#   prompt: str            input: the coordinator's prompt, its one message:
#                          "Do residents over 70 know where their nearest
#                          cooling centre is?"
#   output: dict | None    input: a JSON format for the reply, such as DRAFT
#   = None                 when it is left out: the reply is plain text
#   toolbox: dict          input: each tool's name -> (its definition, the
#                          function that runs it)
#   = TOOLBOX              when it is left out: the project's usual tools
#   on_call=None           input: a function on_call(block, result) that
#                          sees each tool call; None when nobody looks
#   log=quiet              where the log goes; quiet writes it nowhere
def run_subagent(client, who: Subagent, prompt: str, output: dict | None = None, toolbox: dict = TOOLBOX,
                 on_call=None, log=quiet):
    # Step 3:

    # We start the conversation, messages, with one user message: the coordinator's prompt, and nothing else.
    messages = [{"role": "user", "content": prompt}]

    # We log that the subagent starts with 1 message only.
    log(f"[3]   {who.name}: starts with 1 message only")

    # We build the request dict: the model, max_tokens and the subagent's own system prompt (who.prompt).
    request = {"model": MODEL, "max_tokens": 16000, "system": who.prompt}

    # If the subagent has tools, definitions(who.tools, toolbox) adds the definitions of its own tools only.
    if who.tools:
        request["tools"] = definitions(who.tools, toolbox)

    # If a JSON format is given in output, we set output_config, which asks the model for a reply in that format.
    if output:
        request["output_config"] = output

    # We go round at most MAX_ROUNDS times (`_` because the round number isn't used).
    for _ in range(MAX_ROUNDS):
        #   Good practice: give each subagent its own loop, system prompt and tools, so the pages it reads stay in its own context and don't fill the coordinator's.

        #   Bad practice: running every search in the coordinator's own conversation: all the pages pile up in its context, and each request grows and costs more.

        # Step 4:

        # We send the request with this subagent's own messages to the model with client.messages.create().
        #   **request          the dict as named arguments: model=MODEL, ...
        #   messages=messages  this subagent's history, and no one else's
        response = client.messages.create(**request, messages=messages)

        # We append the model's reply to this subagent's messages as an assistant turn.
        messages.append({"role": "assistant", "content": response.content})

        # If stop_reason is "tool_use", the model is waiting for tool results, so we run its tool calls.
        if response.stop_reason == "tool_use":
            # We start an empty list, results, for one tool result per tool call.
            results = []

            # We go through the blocks of the reply (response.content) one at a time, in their order.
            for block in response.content:
                # If the block is not a tool call (it is text, say), continue skips it and goes on to the next block.
                if block.type != "tool_use":
                    continue

                # run_tool(block, who.tools, toolbox) runs the tool call, refusing one outside the role, and we append its result.
                results.append(run_tool(block, who.tools, toolbox))

                # We make a list of the values of the call's input, without their names, for the log: ["cooling centres older residents survey"].
                input_values = list(block.input.values())

                # We log the tool's name and its input values.
                log(f"[4]     uses {block.name} {input_values}")

                # If the caller gave on_call, it sees the block and its result, the last one in results (results[-1]).
                if on_call:
                    on_call(block, results[-1])

            # We append all the results in one user message, to this subagent's messages only.
            messages.append({"role": "user", "content": results})

            # continue jumps to the next round, so the model reads the results.
            continue

        # Any stop_reason other than "end_turn" (such as max_tokens or refusal) means no answer, so we raise AgentStopped with it.
        if response.stop_reason != "end_turn":
            raise AgentStopped(response.stop_reason)

        #   Good practice: return only a subagent's final answer to the coordinator, so what it read on the way doesn't fill the coordinator's context.

        #   Bad practice: passing the subagent's whole conversation up: the coordinator pays for every page it read in each later request, and must dig the answer out.

        # Step 5:

        # We start an empty list, texts, for the text of each text block in the reply.
        texts = []

        # We go through the blocks of the reply (response.content) one at a time, in their order.
        for block in response.content:
            # If the block is text, we append its words (block.text) to texts; any other block is left out.
            if block.type == "text":
                texts.append(block.text)

        # If output is set, the reply is JSON in the last text block, so final is texts[-1].
        if output:
            final = texts[-1]
        else:
            # If not, "".join(texts) glues the texts into one, and that is final.
            final = "".join(texts)

        # We log that 1 message goes back and how many others stay behind.
        log(f"[5]     returns 1 message; the other {len(messages) - 1} stay behind")

        # If output is set, json.loads(final) turns the JSON reply into Python data, and we return that.
        if output:
            return json.loads(final)

        # If not, we return the plain text as it is.
        return final

    # If the subagent still calls tools after MAX_ROUNDS rounds, we raise AgentStopped("round limit"); a caller such as delegate(client, call, log) turns it into a failed result.
    raise AgentStopped("round limit")
