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


# We define run_subagent(): it runs one subagent and sends faulty work back to it; schema is the format of the reply, check(text, sources) lists what is wrong with it (-> Result).
def run_subagent(client, who: Definition, prompt: str, *, schema: dict | None = None, check=accept_all, log=quiet) -> Result:
    # The request holds the model, the most tokens of a reply, and the subagent's system prompt (who.prompt).
    request = {"model": MODEL, "max_tokens": 16000, "system": who.prompt}

    # If TOOLS lists tools for this subagent (`:=` keeps them in tools), they go into the request; synthesis has none.
    if tools := TOOLS.get(who.name):
        request["tools"] = tools

    # If a schema is given, structured outputs (output_config) make a complete reply JSON in this format.
    if schema:
        request["output_config"] = {"format": {"type": "json_schema", "schema": schema}}

    # The conversation starts with one user message, the prompt; result is an empty Result, and hand_overs counts the hand-overs so far.
    messages, result, hand_overs = [{"role": "user", "content": prompt}], Result(), 0

    # We go round at most MAX_ROUNDS times, a safety net only.
    for _ in range(MAX_ROUNDS):
        # We send the request and the messages so far to the model with client.messages.create() (`**` passes the dict as named arguments).
        response = client.messages.create(**request, messages=messages)

        # If the reply has content, we add it to the conversation as the assistant's message.
        if response.content:
            messages.append({"role": "assistant", "content": response.content})

        # If the model asked for tools (stop_reason "tool_use"), use_tools() runs them and keeps their sources in result.sources.
        if response.stop_reason == "tool_use":
            # The tool results go back as one user message.
            messages.append({"role": "user", "content": use_tools(response.content, result.sources)})

            # continue starts the next round at once.
            continue

        # A reply that was cut off or refused (any stop_reason but "end_turn") is not a hand-over, whatever it says.
        if response.stop_reason != "end_turn":
            # We keep the stop_reason in result.stopped, for the notes.
            result.stopped = response.stop_reason

            # We return what we have.
            return result

        # We collect the text blocks of the reply (the brackets are a short for loop).
        texts = [block.text for block in response.content if block.type == "text"]

        # The JSON is in the last text block (texts[-1]); it is the hand-over.
        result.text = texts[-1] if texts else ""

        # check() reads the hand-over against the sources and returns its problems, and hand_overs goes up by 1.
        problems, hand_overs = check(result.text, result.sources), hand_overs + 1

        # With no problem, or after MAX_HAND_OVERS tries, we return the result.
        if not problems or hand_overs == MAX_HAND_OVERS:
            return result

        #   Good practice: send a bad hand-over back into the same subagent's conversation, where its tool results still are, with a cap on tries, instead of patching it later.

        #   Bad practice: patching a wrong excerpt in a later step: that step can only invent a fix, and the subagent is never told, so it makes the same mistake next time.

        # Step 4:

        # We log that the hand-over goes back to this subagent (who.name).
        log(f"[4] back to {who.name}: correct it and hand it over again")

        # The problems, one per line, go at the end of its own conversation, where its tool results with the sources still are.
        messages.append({"role": "user", "content": "This can't be used yet:\n" + "\n".join(f"- {p}" for p in problems)
                         + "\nCorrect it and hand over the whole result again, in the same format."})

    # A subagent that uses all MAX_ROUNDS without a hand-over that ends the loop is marked as stopped, for the notes.
    result.stopped = "round limit"

    # We return the result with what it has so far.
    return result


def use_tools(blocks: list, sources: dict[str, dict]) -> list[dict]:
    """Run the tool calls of one reply, and remember every source they return."""
    results = []
    for block in (b for b in blocks if b.type == "tool_use"):
        found, error = call_tool(block.name, block.input)
        sources.update({source["url"]: source for source in found})
        results.append(as_result(block, found, error))
    return results
