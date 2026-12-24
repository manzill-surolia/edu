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


def run_subagent(client, who: Subagent, prompt: str, output: dict | None = None, toolbox: dict = TOOLBOX,
                 on_call=None, log=quiet):
    """Return the subagent's last message.

    It is parsed when `output` is a JSON format.
    on_call(block, result) sees each tool call.
    """
    # Step 3: Start each subagent fresh: subagents do not automatically inherit parent context or share memory.
    #
    #   A subagent is a new conversation, not the next turn of the coordinator's: in the scripted run the web-search subagent never hears of the $2 million budget, because the prompt it was given doesn't name it.
    #
    #   Good practice: start each subagent as a new conversation whose first message is its task, because the API keeps no memory: a subagent knows only the messages you send it.
    #   Bad practice: expecting a subagent to remember earlier calls or share memory with other subagents: each one knows only the messages in its own request.
    #
    #   So the subagent's message list starts with exactly one message, the coordinator's prompt: run_subagent(client, who, prompt, output, toolbox, on_call, log) builds it.
    # The new list holds one user message, the prompt; none of the coordinator's messages is copied in.
    messages = [{"role": "user", "content": prompt}]
    log(f"[3]   {who.name}: starts with 1 message only")

    request = {"model": MODEL, "max_tokens": 16000, "system": who.prompt}
    if who.tools:
        request["tools"] = definitions(who.tools, toolbox)
    if output:
        request["output_config"] = output
    for _ in range(MAX_ROUNDS):
        # Step 4: Let the subagent work in its own loop, with its own tools: subagents operate with isolated context.
        #
        #   While the web-search subagent looks for evidence on street trees, the pages it gets back pile up in its own conversation; the coordinator never sees them, and the subagent never sees the coordinator's.
        #
        #   Good practice: give each subagent its own loop, system prompt and tools, so the pages it reads stay in its own context and don't fill the coordinator's.
        #   Bad practice: running every search in the coordinator's own conversation: all the pages pile up in its context, and each request grows and costs more.
        #
        #   So each round calls Claude with this subagent's own system prompt and tools, and adds every reply and tool result to its own list: run_subagent(client, who, prompt, ...) keeps that list.
        # request holds who.prompt, the subagent's own system prompt, and definitions(who.tools, toolbox), only the tools of its role.
        response = client.messages.create(**request, messages=messages)
        messages.append({"role": "assistant", "content": response.content})
        # run_tool(block, who.tools, toolbox) runs each tool call, refusing one outside the role; the results join this subagent's list only.
        if response.stop_reason == "tool_use":
            results = []
            for block in (b for b in response.content if b.type == "tool_use"):
                results.append(run_tool(block, who.tools, toolbox))
                log(f"[4]     uses {block.name} {list(block.input.values())}")
                if on_call:
                    on_call(block, results[-1])
            messages.append({"role": "user", "content": results})
            continue

        if response.stop_reason != "end_turn":
            raise AgentStopped(response.stop_reason)

        # Step 5: Route all subagent communication through the coordinator: return only the subagent's last message.
        #
        #   The web-search subagent may read three pages to answer one question, but the coordinator needs only its conclusion: passing every page up would fill the coordinator's context with text it never asked for.
        #
        #   Good practice: return only a subagent's final answer to the coordinator, so what it read on the way doesn't fill the coordinator's context.
        #   Bad practice: passing the subagent's whole conversation up: the coordinator pays for every page it read in each later request, and must dig the answer out.
        #
        #   So when Claude ends its turn, only the text of that last reply goes back to the coordinator, as the return value of run_subagent(client, who, prompt, output, ...).
        # Only the text blocks of the final reply are kept; the pages read on the way stay in messages and are dropped.
        texts = [b.text for b in response.content if b.type == "text"]
        # A JSON reply is in the last text block, and json.loads(final) turns it into data; plain text is joined.
        final = texts[-1] if output else "".join(texts)
        log(f"[5]     returns 1 message; the other {len(messages) - 1} stay behind")
        return json.loads(final) if output else final
    # A subagent still calling tools after MAX_ROUNDS rounds raises AgentStopped; a caller such as delegate(client, call, log) turns it into a failed result.
    raise AgentStopped("round limit")
