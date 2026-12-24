"""
Keeps a long session coherent with compaction and a memory file.

  - Compaction summarises earlier turns and the session goes on.
  - Durable facts go to a scratchpad that the next session reads back.
  - Server-side compaction: the full response.content goes into history.

Run:
  python 06_compaction_and_memory.py          offline: local compaction
                                              and a scratchpad across two
                                              sessions
  python 06_compaction_and_memory.py --live   server-side compaction loop
                                              (beta)
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

MODEL = os.environ.get("CLAUDE_MODEL", "claude-opus-5-6")


# ---------------------------------------------------------------------------
# Part 1 · Client-side compaction.
#
# When the estimated history size passes TRIGGER, keep the last KEEP_RECENT turns
# word for word and replace everything older with one structured summary turn.
# The summary has fixed sections, so goals and decisions always survive.
# Offline, summarise() is a stand-in. Live, you would ask Claude to fill the same
# sections through structured outputs.
# ---------------------------------------------------------------------------
TRIGGER_CHARS = 250
KEEP_RECENT = 2


def size(history: list[dict]) -> int:
    return sum(len(m["content"]) for m in history)


def summarise(turns: list[dict]) -> dict:
    # Compaction runs again and again in a long session, so the turns being
    # summarised can include an EARLIER summary. Carry its decisions forward.
    # A summary that rebuilds itself only from raw turns forgets everything that
    # was compacted the previous time.
    decisions = []
    for m in turns:
        if m["content"].startswith("<summary_of_earlier_conversation>"):
            body = m["content"].split("\n", 1)[1].rsplit("\n", 1)[0]
            decisions += json.loads(body)["decisions"]
        elif m["content"].startswith("DECISION"):
            decisions.append(m["content"])
    return {
        "goal": "Migrate the inventory service from CSV exports to Parquet.",
        "decisions": decisions,
        "open_questions": ["Which partitioning key for the Parquet files?"],
        "summarised_turns": len(turns),
    }


def compact(history: list[dict]) -> list[dict]:
    if size(history) <= TRIGGER_CHARS:
        return history
    old, recent = history[:-KEEP_RECENT], history[-KEEP_RECENT:]
    summary = summarise(old)
    note = {"role": "user", "content": "<summary_of_earlier_conversation>\n" + json.dumps(summary, indent=2)
            + "\n</summary_of_earlier_conversation>"}
    return [note] + recent


# ---------------------------------------------------------------------------
# Part 2 · Session memory (scratchpad file).
#
# A file the harness owns. It is read at session start and rewritten at session
# end. It survives restarts, crashes and new conversations, unlike anything in
# the context window. Anthropic's memory tool (type "memory_20250818") lets
# Claude manage a directory like this itself; the principle is the same.
# ---------------------------------------------------------------------------
MEMORY = Path(tempfile.gettempdir()) / "ccaf_5_8_memory.json"


def load_memory() -> dict:
    return json.loads(MEMORY.read_text()) if MEMORY.exists() else {"decisions": [], "dead_ends": [], "next_steps": []}


def save_memory(memory: dict) -> None:
    MEMORY.write_text(json.dumps(memory, indent=2, sort_keys=True))


def session_opening(memory: dict) -> str:
    # The memory goes into the FIRST user turn of the new session, so Claude
    # starts with the decisions instead of rediscovering them.
    return f"<project_memory>\n{json.dumps(memory, indent=2)}\n</project_memory>\n\nContinue the task."


# ---------------------------------------------------------------------------
# Part 3 · Server-side compaction (beta). The API watches the input size and,
# past its trigger, returns a compaction block in place of the older context.
# The one rule: append response.content (all blocks) to the history, not just the
# text. If you drop the compaction block, the next request resends the whole
# uncompacted history.
# ---------------------------------------------------------------------------
def live_compaction_loop(prompts: list[str]) -> None:
    import anthropic

    client = anthropic.Anthropic()
    messages: list = []
    for prompt in prompts:
        messages.append({"role": "user", "content": prompt})
        response = client.beta.messages.create(
            betas=["compact-2026-01-12"],
            model=MODEL,
            max_tokens=16000,
            messages=messages,
            context_management={"edits": [{"type": "compact_20260112"}]},
        )
        messages.append({"role": "assistant", "content": response.content})  # full content, never just text
        text = next((b.text for b in response.content if b.type == "text"), "")
        print(f"  > {prompt[:50]}\n    {text[:120]}...")


if __name__ == "__main__":
    MEMORY.unlink(missing_ok=True)

    # Session 1: a long conversation that gets compacted along the way.
    history = []
    for turn in [
        "User: our nightly CSV export takes 3 hours.",
        "Assistant: the bottleneck is pandas loading 2 GB files into memory.",
        "DECISION: use pyarrow streaming instead of pandas (pandas ran out of memory).",
        "User: what about partitioning?",
        "DECISION: name output files inventory_<yyyy>_<mm>.parquet.",
        "Assistant: next, benchmark pyarrow on last month's export.",
        "User: ok, let's stop here for today.",
    ]:
        history.append({"role": "user", "content": turn})
        history = compact(history)
    print(f"Session 1 history after compaction: {len(history)} messages, {size(history)} chars")
    print(history[0]["content"][:300], "...\n")

    memory = load_memory()
    memory["decisions"] = ["Use pyarrow streaming", "Files: inventory_<yyyy>_<mm>.parquet"]
    memory["dead_ends"] = ["pandas: out of memory on 2 GB files"]
    memory["next_steps"] = ["Benchmark pyarrow on last month's export"]
    save_memory(memory)
    print(f"Session memory written to {MEMORY}\n")

    # Session 2: a brand-new conversation. Without the memory file it would
    # start over, and maybe even try pandas again.
    print("Session 2 opens with:\n" + session_opening(load_memory()))

    if "--live" in sys.argv:
        print("\nServer-side compaction (beta):")
        live_compaction_loop([
            "Help me plan a CSV-to-Parquet migration for an inventory service.",
            "Now list the risks.",
            "Draft a rollout checklist.",
        ])
