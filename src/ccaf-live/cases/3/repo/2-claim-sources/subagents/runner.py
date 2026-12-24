"""
The loop that runs one subagent, and sends faulty work back to it.

A subagent gets its system prompt and one message.
  - It uses its tool until it has something to hand over.
  - `check` reads that hand-over.
  - Problems go back to the same subagent,
    which still has its sources in front of it.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from claude_env import MODEL
from prompts.files import Definition
from subagents.tools import TOOLS, as_result, call_tool

MAX_HAND_OVERS = 3
MAX_ROUNDS = 12  # safety net only


def quiet(line: str) -> None:
    """The default log: say nothing."""


def accept_all(text: str, sources: dict) -> list[str]:
    """The default check: nobody looks at the hand-over."""
    return []


@dataclass
class Result:
    """What one subagent handed over, and every source it read."""
    text: str = ""  # its last complete hand-over
    sources: dict[str, dict] = field(default_factory=dict)  # url -> what the tool returned
    stopped: str = ""  # why it ended early; empty when it did its job


def run_subagent(client, who: Definition, prompt: str, *, schema: dict | None = None, check=accept_all, log=quiet) -> Result:
    """`schema` is the format of the reply. `check(text, sources)` returns what is wrong with it, as a list."""
    request = {"model": MODEL, "max_tokens": 16000, "system": who.prompt}
    if tools := TOOLS.get(who.name):
        request["tools"] = tools
    if schema:  # structured outputs: a complete reply is JSON in this format
        request["output_config"] = {"format": {"type": "json_schema", "schema": schema}}
    messages, result, hand_overs = [{"role": "user", "content": prompt}], Result(), 0

    for _ in range(MAX_ROUNDS):
        response = client.messages.create(**request, messages=messages)
        if response.content:
            messages.append({"role": "assistant", "content": response.content})
        if response.stop_reason == "tool_use":
            messages.append({"role": "user", "content": use_tools(response.content, result.sources)})
            continue
        if response.stop_reason != "end_turn":  # cut off or refused: not a hand-over, whatever it says
            result.stopped = response.stop_reason
            return result

        texts = [block.text for block in response.content if block.type == "text"]
        result.text = texts[-1] if texts else ""  # the JSON is in the last text block
        problems, hand_overs = check(result.text, result.sources), hand_overs + 1
        if not problems or hand_overs == MAX_HAND_OVERS:
            return result
        # Step 4: Treat a lost source as a CONTRACT VIOLATION: fix the subagent, not the synthesis layer.
        #
        #   Only web search still has that page in front of it; synthesis never saw the page, so if a wrong excerpt reached it, the best it could do is guess.
        #
        #   Good practice: send a bad hand-over back into the same subagent's conversation, where its tool results still are, with a cap on tries, instead of patching it later.
        #   Bad practice: patching a wrong excerpt in a later step: that step can only invent a fix, and the subagent is never told, so it makes the same mistake next time.
        #
        #   The fix sends the problems back into the same subagent's conversation, for a whole new hand-over, at most MAX_HAND_OVERS in all: run_subagent(client, who, prompt, schema, check, log).
        # Only problems get this far: a clean hand-over, or the last one allowed, has already returned.
        log(f"[4] back to {who.name}: correct it and hand it over again")
        # They go at the end of its own conversation, where its tool results with the sources still are.
        messages.append({"role": "user", "content": "This can't be used yet:\n" + "\n".join(f"- {p}" for p in problems)
                         + "\nCorrect it and hand over the whole result again, in the same format."})
    # A subagent that uses all MAX_ROUNDS without a hand-over that ends the loop is marked as stopped, for the notes.
    result.stopped = "round limit"
    return result


def use_tools(blocks: list, sources: dict[str, dict]) -> list[dict]:
    """Run the tool calls of one reply, and remember every source they return."""
    results = []
    for block in (b for b in blocks if b.type == "tool_use"):
        found, error = call_tool(block.name, block.input)
        sources.update({source["url"]: source for source in found})
        results.append(as_result(block, found, error))
    return results
