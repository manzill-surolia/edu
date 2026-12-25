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


# run_subagent(): runs one subagent until it hands over, and sends faulty work back to it.
#   def run_subagent(...)       makes a function with this name;
#                               coordinator/pipeline.py runs it
#   client                      the connection to the model
#   who: Definition             input: the subagent from its agent file:
#                               its name, "web-search", and its prompt
#   prompt: str                 input: the one message it gets: the topic,
#                               the domains and the fields to return
#   *                           the inputs after it are given by name
#   schema: dict | None = None  input: the format of the reply; None when
#                               the reply may be free text
#   check=accept_all            input: check(text, sources) lists what is
#                               wrong with a hand-over; accept_all: nothing
#   log=quiet                   where the log goes; quiet writes it nowhere
#   -> Result                   returns a Result: the last hand-over, every
#                               source read, and why it stopped early
def run_subagent(client, who: Definition, prompt: str, *, schema: dict | None = None, check=accept_all, log=quiet) -> Result:
    # The request holds the model, the most tokens of a reply, and the subagent's system prompt (who.prompt).
    request = {"model": MODEL, "max_tokens": 16000, "system": who.prompt}

    # TOOLS.get() gives the tools listed for this subagent, or None when it has none (synthesis).
    tools = TOOLS.get(who.name)

    # If it has tools, they go into the request.
    if tools:
        request["tools"] = tools

    # If a schema is given, structured outputs (output_config) make a complete reply JSON in this format.
    if schema:
        request["output_config"] = {"format": {"type": "json_schema", "schema": schema}}

    # The conversation starts with one user message, the prompt.
    messages = [{"role": "user", "content": prompt}]

    # result is an empty Result; the tools' sources and the hand-over go into it.
    result = Result()

    # hand_overs counts the hand-overs so far.
    hand_overs = 0

    # We go round at most MAX_ROUNDS times, a safety net only.
    for _ in range(MAX_ROUNDS):
        # We send the request and the messages so far to the model with client.messages.create() (`**` passes the dict as named arguments).
        #   **request          model=..., max_tokens=..., system=..., and
        #                      tools= and output_config= when they are set
        #   messages=messages  the whole conversation so far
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

        # texts will hold the text blocks of the reply.
        texts = []

        # We go through the blocks of the reply, in their order.
        for block in response.content:
            # A text block's words go into texts; any other block is left out.
            if block.type == "text":
                texts.append(block.text)

        # If the reply has text, the last text block (texts[-1]) holds the JSON: it is the hand-over.
        if texts:
            result.text = texts[-1]
        else:
            # A reply without text hands over an empty text.
            result.text = ""

        # check() reads the hand-over against the sources and returns its problems.
        problems = check(result.text, result.sources)

        # hand_overs goes up by 1.
        hand_overs += 1

        # With no problem, or after MAX_HAND_OVERS tries, we return the result: the cap keeps a subagent from trying forever.
        if not problems or hand_overs == MAX_HAND_OVERS:
            return result

        #   Good practice: send a bad hand-over back into the same subagent's conversation, where its tool results still are, with a cap on tries, instead of patching it later.

        #   Bad practice: patching a wrong excerpt in a later step: that step can only invent a fix, and the subagent is never told, so it makes the same mistake next time.

        # Step 4:

        # We log that the hand-over goes back to this subagent (who.name).
        log(f"[4] back to {who.name}: correct it and hand it over again")

        # problem_lines will hold the problems, one line each.
        problem_lines = []

        # We go through the problems that check() found.
        for problem in problems:
            # Each problem becomes a line that starts with "- ".
            problem_lines.append(f"- {problem}")

        # The message says what is wrong, one problem per line ("\n".join), and asks for the whole result again.
        feedback = ("This can't be used yet:\n" + "\n".join(problem_lines)
                    + "\nCorrect it and hand over the whole result again, in the same format.")

        # The message goes at the end of the subagent's own conversation, where its tool results with the sources still are.
        messages.append({"role": "user", "content": feedback})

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
