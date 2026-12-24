"""
Times the same work run as a chain and run in parallel.

  - A chain fits when each step needs the one before; a gate can stop it.
  - Parallel fits independent subtasks: sectioning, or voting.
  - Parallel cuts the wall-clock time, not the tokens.

Run:
  python 02-planning/sequential_vs_parallel.py   offline; simulated
                                                 calls, both timed
"""

from __future__ import annotations

import asyncio
import time
from collections import Counter


async def fake_call(label: str, seconds: float = 0.3) -> str:
    """Stand-in for one model or tool call (await client.messages.create(...) with AsyncAnthropic)."""
    await asyncio.sleep(seconds)
    return f"<{label}>"


# ---------------------------------------------------------------------------
# Sequential: prompt chaining with a gate.
# Each step consumes the previous output. The gate is plain code: if the
# outline is empty, stop before paying for the later steps.
# ---------------------------------------------------------------------------
async def sequential(topic: str) -> str:
    outline = await fake_call(f"outline:{topic}")
    if not outline:                      # gate: validate before continuing
        raise ValueError("empty outline")
    draft = await fake_call(f"draft:{outline}")
    return await fake_call(f"edit:{draft}")


# ---------------------------------------------------------------------------
# Parallel, sectioning: independent reviews of the same document run at once.
# asyncio.gather starts all calls together; total time ~ the slowest call.
# ---------------------------------------------------------------------------
async def parallel_sectioning(doc: str) -> list[str]:
    aspects = ["security", "performance", "style"]
    return await asyncio.gather(*(fake_call(f"review-{a}:{doc}") for a in aspects))


# ---------------------------------------------------------------------------
# Parallel, voting: run the same judgement N times and take the majority.
# Raises confidence on borderline classifications at N x the token cost.
# ---------------------------------------------------------------------------
async def parallel_voting(text: str, n: int = 5) -> str:
    async def vote(i: int) -> str:
        await asyncio.sleep(0.3)
        return "spam" if i % 3 else "not_spam"   # simulated disagreement
    votes = await asyncio.gather(*(vote(i) for i in range(n)))
    label, count = Counter(votes).most_common(1)[0]
    return f"{label} ({count}/{n} votes)"


# ---------------------------------------------------------------------------
# Parallel tool calls inside ONE agent turn.
# When a response holds several tool_use blocks, run them concurrently and
# return every tool_result together, in a single user message.
# ---------------------------------------------------------------------------
async def handle_parallel_tool_uses(tool_uses: list[dict]) -> dict:
    outputs = await asyncio.gather(*(fake_call(t["name"]) for t in tool_uses))
    return {
        "role": "user",
        "content": [
            {"type": "tool_result", "tool_use_id": t["id"], "content": out}
            for t, out in zip(tool_uses, outputs)
        ],
    }


async def main() -> None:
    for name, coro in [
        ("sequential (3 dependent steps)", sequential("caching")),
        ("parallel sectioning (3 reviews)", parallel_sectioning("design.md")),
        ("parallel voting (5 votes)", parallel_voting("WIN A PRIZE")),
    ]:
        start = time.perf_counter()
        result = await coro
        print(f"{name:<34} {time.perf_counter() - start:.2f}s  {result}")
    msg = await handle_parallel_tool_uses([{"id": "t1", "name": "weather"}, {"id": "t2", "name": "calendar"}])
    print("one user message with", len(msg["content"]), "tool_result blocks")


if __name__ == "__main__":
    asyncio.run(main())
