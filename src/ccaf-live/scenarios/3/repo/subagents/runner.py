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
    # Step 3: Start the subagent with a new list that holds one message.
    #   Why: the coordinator's history is not passed on by itself.
    #   - A fact such as the budget is known here only if the coordinator
    #     wrote it into the prompt.
    messages = [{"role": "user", "content": prompt}]
    log(f"[3]   {who.name}: starts with 1 message only")

    request = {"model": MODEL, "max_tokens": 16000, "system": who.prompt}
    if who.tools:
        request["tools"] = definitions(who.tools, toolbox)
    if output:
        request["output_config"] = output
    for _ in range(MAX_ROUNDS):
        # Step 4: Let the subagent work in its own loop, with its own tools.
        #   Why: what it reads on the way is added to this list only.
        #   - It has its own system prompt too, not the coordinator's.
        response = client.messages.create(**request, messages=messages)
        messages.append({"role": "assistant", "content": response.content})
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

        # Step 5: Return only the last message to the coordinator.
        #   Why: it keeps the coordinator's context small.
        #   - The pages the subagent read stay here and are dropped.
        texts = [b.text for b in response.content if b.type == "text"]
        final = texts[-1] if output else "".join(texts)  # a JSON reply is in the last text block
        log(f"[5]     returns 1 message; the other {len(messages) - 1} stay behind")
        return json.loads(final) if output else final
    raise AgentStopped("round limit")
