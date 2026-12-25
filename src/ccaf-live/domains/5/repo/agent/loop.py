"""
The agent loop: Claude picks a tool, the code runs it and sends the result back, until Claude ends its turn.

Every program of this project that gives Claude tools uses this one. It only ever adds to the history. An earlier part is
never changed, because newer Claude models can refuse a request in which something before their own replies was changed.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from claude_env import MODEL

MAX_ROUNDS = 12  # safety net only


@dataclass
class Call:
    """One tool call: what Claude asked for, and what was sent back to it."""
    name: str
    input: dict
    result: dict  # {"content": [...], "isError": bool}


@dataclass
class Run:
    """What happened after one message."""
    answer: str = ""
    finished: bool = False  # True only when the model ended its turn normally, with an answer
    stopped_by: str = ""  # the last stop_reason, or "round limit"
    calls: list[Call] = field(default_factory=list)  # in the order the model asked for them
    messages: list[dict] = field(default_factory=list)  # the whole history, with this run at the end


def quiet(line: str) -> None:
    """The default log: say nothing."""


def words(response) -> str:
    return "".join(b.text for b in response.content if b.type == "text")


def as_text(messages: list[dict]) -> str:
    """Everything that Claude reads in these messages, as one text. For sizes, checks and the scripted Claude."""
    parts = []
    for message in messages:
        blocks = [message["content"]] if isinstance(message["content"], str) else message["content"]
        for block in blocks:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict):  # what our code wrote: a text block or a tool result
                parts += [block["text"]] if block["type"] == "text" else [c["text"] for c in block["content"]]
            elif block.type == "text":  # what the model wrote
                parts.append(block.text)
            elif block.type == "tool_use":
                parts.append(f"{block.name} {json.dumps(block.input)}")
    return "\n".join(parts)


# run_agent(): loops until the model ends its turn; each request passes the complete conversation history (in Claude Code, claude --continue does that; in the Agent SDK, ClaudeSDKClient).
#   def run_agent(...)  makes a function with this name
#   client              input: the connection to the model
#   request             input: the new message, a text or text blocks
#   *                   the inputs after it are given by name: system=...
#   system: str         input: the instructions for the model
#   tools: list[dict]   input: the tools that the model may ask for
#   call_tool           input: our function that runs one tool; a check or
#                       a cut of its result goes around it
#   history=()          input: the messages so far, () when there are none;
#                       they go along, so subsequent API requests make sense
#   max_rounds: int     input: the most rounds; 12 when not given
#   -> Run              returns a Run: the answer, the calls, the history
def run_agent(client, request, *, system: str, tools: list[dict], call_tool, history=(), max_rounds: int = MAX_ROUNDS) -> Run:
    # The messages of this request: the earlier ones, then the new one.
    #   [*history, {...}]   a new list: history's items, then one more
    #   *history            lays the earlier messages out, one by one
    #   "role": "user"      the new message comes from the user's side
    #   "content": request  its words: the text or the text blocks
    messages = [*history, {"role": "user", "content": request}]

    # We make the Run that we return in the end; it holds the same list messages, so it always has the whole history.
    run = Run(messages=messages)

    # We go round at most max_rounds times (_ is a name for a number that nobody reads).
    for _ in range(max_rounds):
        # One request to the model, with everything said so far.
        #   client.messages.create(...)  sends a request, gives the reply
        #   model=MODEL                  which model answers
        #   max_tokens=16000             the most tokens a reply may have
        #   system=system                the instructions
        #   tools=tools                  the tools the model may ask for
        #   messages=list(messages)      a copy of the whole history
        response = client.messages.create(model=MODEL, max_tokens=16000, system=system, tools=tools, messages=list(messages))

        # We note in run.stopped_by why the model stopped: its stop_reason, such as "tool_use" or "end_turn".
        run.stopped_by = response.stop_reason

        # If the reply has content, append() adds it at the end of the history as the assistant's message, unchanged.
        if response.content:
            messages.append({"role": "assistant", "content": response.content})

        # The stop_reason "tool_use" means the model asks for tools: we run them, send the results and go round again.
        if response.stop_reason == "tool_use":
            # [] is an empty list. It will hold the result of every tool that this reply asks for.
            results = []

            # We go through the blocks of the reply (response.content), one by one; only some of them are tool calls.
            for block in response.content:
                # If the block is not a tool call (its type is not "tool_use"), it asks for nothing, so we skip it: continue goes on with the next block.
                if block.type != "tool_use":
                    continue

                # call_tool() runs the tool that the model named (block.name) with the input it gave (block.input), and returns the tool's result.
                result = call_tool(block.name, block.input)

                # We note the call in run.calls: a Call with the tool's name, its input and its result.
                #   Call(...)              one Call made from these three
                #   run.calls.append(...)  adds it at the end of the list
                run.calls.append(Call(block.name, block.input, result))

                # We add the result to results, in the form the API wants.
                #   "type": "tool_result"          says what this block is
                #   "tool_use_id": block.id        the call that it answers
                #   "content": result["content"]   what the tool gave back
                #   "is_error": result["isError"]  True when the tool failed
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": result["content"], "is_error": result["isError"]})

            # All results of one reply go back in one user message, at the end of the history.
            messages.append({"role": "user", "content": results})

            # continue starts the next round, in which the model reads the results.
            continue

        # "end_turn" with words is the only normal way out, so we set run.finished to False first: after max_tokens or a refusal it stays so.
        run.finished = False

        # If the stop_reason is "end_turn", the model ended its turn by itself, and only then do we look at its words.
        if response.stop_reason == "end_turn":
            # words() gives the text of the reply.
            reply_text = words(response)

            # The str method strip() takes the spaces off both ends of the text.
            trimmed_text = reply_text.strip()

            # bool() is True when any text is left: a reply without words does not count as finished.
            run.finished = bool(trimmed_text)

        # If the run finished, the answer is the words of the reply, and we return the run: the loop ends here.
        if run.finished:
            # words() gives the text of the reply, and it goes into run.answer.
            run.answer = words(response)

            # We return the run, and the loop ends here.
            return run

        # The run did not finish, so run.answer gets a note (an f-string) with the stop_reason in it, such as "[no answer: max_tokens]".
        run.answer = f"[no answer: {response.stop_reason}]"

        # We return the run, and the loop ends here.
        return run

    # Here the rounds are used up, so we note in run.stopped_by why the loop stopped: "round limit".
    run.stopped_by = "round limit"

    # run.answer gets a note (an f-string) with the number of rounds in it, such as "[no answer: 12 rounds without an end]".
    run.answer = f"[no answer: {max_rounds} rounds without an end]"

    # We return the run; its finished is still False.
    return run
