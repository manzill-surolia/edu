"""
The agent loop: Claude picks a tool, the code runs it and sends the result back, until Claude ends its turn.

Run keeps what really happened: which tools were called, with what, and what came back. agent/explore.py judges a
question by that, not by the answer.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from claude_env import MODEL

MAX_ROUNDS = 8  # safety net only
SYSTEM = """You help engineers explore a codebase they don't know. Start with the one tool that fits the question best.
Answer in a few lines, with the file and line of every place you report."""


@dataclass
class Run:
    """What happened in one conversation."""
    answer: str = ""
    finished: bool = False  # True only when Claude ended its turn normally
    calls: list[tuple[str, dict]] = field(default_factory=list)  # (tool, input) in the order Claude asked
    results: list[dict] = field(default_factory=list)  # what each call sent back


def run_agent(client, question: str, *, tools: list[dict], call_tool) -> Run:
    """Loop until Claude ends its turn. The tool descriptions travel with every request, in `tools`."""
    messages = [{"role": "user", "content": question}]
    run = Run()
    for _ in range(MAX_ROUNDS):
        response = client.messages.create(model=MODEL, max_tokens=16000, system=SYSTEM, tools=tools, messages=messages)
        messages.append({"role": "assistant", "content": response.content})
        if response.stop_reason == "tool_use":
            back = []
            for block in (b for b in response.content if b.type == "tool_use"):
                result = call_tool(block.name, block.input)
                run.calls.append((block.name, block.input))
                run.results.append(result)
                back.append({"type": "tool_result", "tool_use_id": block.id,
                             "content": result["content"], "is_error": result["isError"]})
            messages.append({"role": "user", "content": back})
            continue
        answer = "".join(b.text for b in response.content if b.type == "text")
        run.finished = response.stop_reason == "end_turn" and bool(answer.strip())  # not when cut off, refused or empty
        run.answer = answer if run.finished else f"[no answer: {response.stop_reason}]"
        return run
    run.answer = "[stopped: round limit reached]"
    return run
