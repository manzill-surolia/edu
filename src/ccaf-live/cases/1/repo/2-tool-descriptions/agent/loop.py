"""
The agent loop: Claude picks a tool, the code runs it and sends the result back, until Claude ends its turn.

Run keeps what really happened: which tools were called and what came back. evals/compare.py judges a run by that,
not by the answer.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from claude_env import MODEL

MAX_ROUNDS = 6  # safety net only


@dataclass
class Run:
    """What happened in one conversation."""
    answer: str = ""
    finished: bool = False  # True only when Claude ended its turn normally
    calls: list[str] = field(default_factory=list)  # tools that Claude asked for, in order
    results: list[dict] = field(default_factory=list)  # what each call sent back


def run_agent(client, request: str, *, system: str, tools: list[dict], call_tool) -> Run:
    """Loop until Claude ends its turn. The tool descriptions travel with every request, in `tools`."""
    messages = [{"role": "user", "content": request}]
    run = Run()
    for _ in range(MAX_ROUNDS):
        response = client.messages.create(model=MODEL, max_tokens=16000, system=system, tools=tools, messages=messages)
        messages.append({"role": "assistant", "content": response.content})
        if response.stop_reason == "tool_use":
            back = []
            for block in (b for b in response.content if b.type == "tool_use"):
                result = call_tool(block.name, block.input)
                run.calls.append(block.name)
                run.results.append(result)
                back.append({"type": "tool_result", "tool_use_id": block.id,
                             "content": result["content"], "is_error": result["isError"]})
            messages.append({"role": "user", "content": back})
            continue
        run.finished = response.stop_reason == "end_turn"  # not when it was cut off (max_tokens) or refused
        run.answer = ("".join(b.text for b in response.content if b.type == "text") if run.finished
                      else f"[stopped early: {response.stop_reason}]")
        return run
    run.answer = "[stopped: round limit reached]"
    return run
