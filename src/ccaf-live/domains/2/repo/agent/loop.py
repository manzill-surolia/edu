"""
The agent loop: Claude picks a tool, the code runs it and sends the result back, until Claude ends its turn.

Every program of this project uses this one. Run keeps what really happened: which tools were called, with what input,
and what came back. Judge a run by that, not by the words of the answer.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from claude_env import MODEL

MAX_ROUNDS = 12  # safety net only


@dataclass
class Call:
    """One tool call: what Claude asked for, and what the tool sent back."""
    name: str
    input: dict
    result: dict  # {"content": [...], "isError": bool}


@dataclass
class Run:
    """What happened in one conversation."""
    answer: str = ""
    finished: bool = False  # True only when Claude ended its turn normally, with an answer
    stopped_by: str = ""  # the last stop_reason, or "round limit"
    calls: list[Call] = field(default_factory=list)  # in the order Claude asked for them
    messages: list[dict] = field(default_factory=list)  # the whole history


def words(response) -> str:
    return "".join(b.text for b in response.content if b.type == "text")


def run_agent(client, request: str, *, system: str, tools: list[dict], call_tool, history=(), first_choice=None,
              max_rounds: int = MAX_ROUNDS) -> Run:
    """Loop until Claude ends its turn. The tool descriptions travel with every request, in `tools`.
    call_tool(name, input) returns {"content": [...], "isError": bool}. It is the one place where a tool runs, so a
    check before a call can be wrapped around it.
    history: the messages of an earlier run that finished, when `request` is the next message of the same conversation.
    first_choice: a tool_choice for the first request. The later ones go out without it, and that means auto: with a forced
    call in every request Claude could never end its turn.
    max_rounds: more for a job of many small steps, such as work on code."""
    messages = [*history, {"role": "user", "content": request}]
    run = Run(messages=messages)
    for round_no in range(max_rounds):
        choice = {"tool_choice": first_choice} if first_choice and round_no == 0 else {}
        response = client.messages.create(model=MODEL, max_tokens=16000, system=system, tools=tools, messages=messages, **choice)
        run.stopped_by = response.stop_reason
        if response.content:
            messages.append({"role": "assistant", "content": response.content})

        if response.stop_reason == "tool_use":
            results = []
            for block in (b for b in response.content if b.type == "tool_use"):
                result = call_tool(block.name, block.input)
                run.calls.append(Call(block.name, block.input, result))
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": result["content"], "is_error": result["isError"]})
            messages.append({"role": "user", "content": results})  # all results of one reply in one message
            continue

        # "end_turn" is the only normal way out. After max_tokens or a refusal no tool of that reply runs, and a reply
        # without words is no answer.
        run.finished = response.stop_reason == "end_turn" and bool(words(response).strip())
        run.answer = words(response) if run.finished else f"[no answer: {response.stop_reason}]"
        return run

    run.stopped_by, run.answer = "round limit", f"[no answer: {max_rounds} rounds without an end]"
    return run
