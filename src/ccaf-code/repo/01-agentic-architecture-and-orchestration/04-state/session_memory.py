"""
Topic 1.10 · State and session management — in-context vs. external memory
Domain 1 · Agentic Architecture & Orchestration (27%)

WHAT THE EXAM TESTS
  - The Messages API is stateless: the client resends the conversation each turn. The
    conversation IS the in-context state.
  - In-context memory: fast, visible to the model, but costs tokens every turn and is lost
    when the session ends or is compacted.
  - External memory (files, DB, key-value, vector store, the memory tool): survives sessions,
    scales past the context window, but must be explicitly read back in.
  - What to persist: durable facts, decisions and progress (task state), not raw transcripts.

KEY IDEAS
  - Pattern: keep a small structured "state" object outside the model; write to it after each
    step; inject a compact view of it at the start of a new session.
  - For long agent runs, a progress file (what is done, what is next) lets a fresh session
    resume after a crash or a context reset.
  - Claude API memory tool: {"type": "memory_20250818", "name": "memory"} lets Claude itself
    read/write files in a memory directory that your code stores.
  - Distractor: "store everything in the prompt forever". Context grows, cost grows, and
    important facts get lost in the middle.

RUN
  python 04-state/session_memory.py     # offline; simulates two sessions sharing external memory
"""

from __future__ import annotations

import json
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass
class TaskState:
    """
    Durable, structured state. Small enough to inject each session, explicit
    enough that code can check it (not a free-text diary).
    """
    goal: str
    done: list[str] = field(default_factory=list)
    next_steps: list[str] = field(default_factory=list)
    facts: dict[str, str] = field(default_factory=dict)


class ExternalMemory:
    """
    External memory backed by a JSON file. Swap for a database, Redis, or a
    vector store; the interface (load / save) stays the same.
    """
    def __init__(self, path: Path):
        self.path = path

    def load(self) -> TaskState | None:
        if not self.path.exists():
            return None
        return TaskState(**json.loads(self.path.read_text()))

    def save(self, state: TaskState) -> None:
        # write-then-rename keeps the file valid even if the process dies mid-write
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(state), indent=2))
        tmp.replace(self.path)


def build_context(state: TaskState, user_msg: str) -> list[dict]:
    """
    Session start: inject a COMPACT view of external state, not the old transcript.
    The model gets what it needs to continue in a few hundred tokens.
    """
    summary = (
        f"<task_state>\ngoal: {state.goal}\ndone: {state.done}\n"
        f"next: {state.next_steps}\nfacts: {state.facts}\n</task_state>"
    )
    return [{"role": "user", "content": f"{summary}\n\n{user_msg}"}]


def session(memory: ExternalMemory, n: int, user_msg: str) -> None:
    state = memory.load() or TaskState(goal="Migrate billing service to Postgres 17",
                                       next_steps=["inventory schemas", "dump data", "restore", "verify"])
    messages = build_context(state, user_msg)  # in-context state for THIS session only
    print(f"session {n}: model sees {len(messages[0]['content'])} chars of state")

    # Pretend the agent completes one step this session, and learns a fact.
    step = state.next_steps.pop(0)
    state.done.append(step)
    if step == "inventory schemas":
        state.facts["schemas"] = "billing, ledger"

    # Persist BEFORE the session ends: the conversation will be gone, the file won't.
    memory.save(state)
    print(f"  did: {step}; saved state -> next: {state.next_steps}")


def memory_tool_request_example() -> dict:
    """Shape of a request that lets Claude manage its own memory files (code stores them)."""
    return {
        "model": "claude-opus-5-6",
        "max_tokens": 16000,
        "tools": [{"type": "memory_20250818", "name": "memory"}],
        "messages": [{"role": "user", "content": "Continue the migration where you left off."}],
    }


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        mem = ExternalMemory(Path(d) / "task_state.json")
        session(mem, 1, "Start the migration.")
        session(mem, 2, "Continue.")  # a brand-new conversation resumes from the file
    print("memory tool request keys:", sorted(memory_tool_request_example()))
