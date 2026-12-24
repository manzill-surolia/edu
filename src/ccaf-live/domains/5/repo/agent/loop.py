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
    finished: bool = False  # True only when Claude ended its turn normally, with an answer
    stopped_by: str = ""  # the last stop_reason, or "round limit"
    calls: list[Call] = field(default_factory=list)  # in the order Claude asked for them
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
            elif block.type == "text":  # what Claude wrote
                parts.append(block.text)
            elif block.type == "tool_use":
                parts.append(f"{block.name} {json.dumps(block.input)}")
    return "\n".join(parts)


# The one agent loop of this project. LongCase.send calls it in context/long_case.py as
# run_agent(self.client, request, ..., history=self.messages), so each request carries the whole talk.
# In Claude Code, claude --continue goes on with the history; in the Agent SDK, ClaudeSDKClient does.
def run_agent(client, request, *, system: str, tools: list[dict], call_tool, history=(), max_rounds: int = MAX_ROUNDS) -> Run:
    """Loop until Claude ends its turn.
    request: the new message, as a text or as a list of text blocks.
    call_tool(name, input) returns {"content": [...], "isError": bool}. It is the one place where a tool runs, so a check
    before a call, or a cut after it, goes around it.
    history: the messages of an earlier run that finished, when `request` is the next message of the same conversation.
    Each request passes the complete conversation history, so subsequent API requests keep the talk coherent."""
    messages = [*history, {"role": "user", "content": request}]
    run = Run(messages=messages)
    for _ in range(max_rounds):
        response = client.messages.create(model=MODEL, max_tokens=16000, system=system, tools=tools, messages=list(messages))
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
