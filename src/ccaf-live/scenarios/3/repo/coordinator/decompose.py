"""
S3.2 · Cover the whole question, then research it in parallel
Domain 1 · Agentic Architecture & Orchestration (27%)

WHAT THE EXAM TESTS
  - A broad question needs subtopics that cover all of it. If the
    coordinator only thinks of trees, every subagent can succeed and the
    report still misses roofs, people and cost.
  - Each subagent gets a different slice, so they don't repeat each
    other's searches.
  - Several Agent calls (the exam says Task calls) in ONE reply run side
    by side. One call per turn runs them in a row.
  - The coordinator picks subagents by what the question needs. "What
    does one street tree cost?" needs one subagent, not the full
    pipeline.

KEY IDEAS
  - A missing area in the report? Look at the coordinator's list of
    subtopics first.
  - Distractor: "the search subagent should use broader queries". Wrong:
    it did the job it was given. The gap was in the plan.
  - Distractor: "tell synthesis to look for gaps instead". Wrong as the
    fix: it can name a gap, but the cause is still the narrow plan.
  - Distractor: "start one subagent per turn, to keep control". Wrong
    for independent work: the waiting times add up. (That is the exam
    answer. In today's Agent SDK and Claude Code a subagent starts in
    the background by default, so calls from separate turns can
    overlap; sdk_team.py sets CLAUDE_CODE_DISABLE_BACKGROUND_TASKS so
    the coordinator waits for each report.)

RUN
  python -m coordinator.decompose          scripted, simulated times
  python -m coordinator.decompose --live   real Claude, measured times
"""

from __future__ import annotations

import time

from coordinator.agent_tool import agent_tool, tool_result
from coordinator.brief import AREAS, QUESTION
from coordinator.loop import Answer, delegate, run_coordinator
from subagents.runner import quiet

SYSTEM = ("You coordinate a research team. Delegate with the Agent tool. Give each subagent one subtopic that no other "
          "subagent has.")
# The Agent tool plus one extra field: which area the subtopic belongs to. So code can check the coverage.
AGENT = agent_tool("web-search", "document-analysis", area={"type": "string", "enum": list(AREAS)})


class ParallelResearch:
    """Takes all Agent calls of one reply: checks the plan, runs it side by side, remembers what is covered."""

    def __init__(self, client, log=quiet, pretend_seconds: dict | None = None):
        self.client, self.log = client, log
        self.pretend_seconds = pretend_seconds  # area -> seconds, for a run without threads
        self.covered: set[str] = set()

    def run_calls(self, calls: list) -> list[dict]:
        areas = [call.input["area"] for call in calls]
        self.log(f"[2] the reply has {len(calls)} Agent calls: {', '.join(areas)}")

        # Step 2: Check the plan before paying for it. If an area has no subtopic, nothing runs; every call
        # gets an error result that says what is missing, so Claude can send a complete set.
        missing = [area for area in AREAS if area not in self.covered | set(areas)]
        if missing:
            self.log(f"[2]   held back, no subtopic for: {', '.join(missing)}")
            note = (f"Not started: no subtopic covers {', '.join(missing)}. Send these calls again together with the "
                    "missing ones, in one reply.")
            return [tool_result(call, note, failed=True) for call in calls]

        # Step 3: The set is complete, so all of these calls are independent work that can start now.
        for call in calls:
            self.log(f"[3]   {call.input['area']}: {call.input['subagent_type']}, {call.input['description']}")
        done = self.side_by_side(calls)

        # Step 5: Return all the results together, one per call, matched by id. The loop sends them in one
        # user message. A subagent that stopped early has covered nothing.
        results = [result for result, _ in done]
        self.covered |= {area for area, result in zip(areas, results) if not result["is_error"]}
        self.log(f"[5]   {len(results)} results sent back in 1 message")
        return results

    def side_by_side(self, calls: list) -> list[tuple[dict, float]]:
        # Step 4: Run every call from the reply at the same time. The browser has no threads, so the scripted
        # run takes them one by one and uses pretend times; --live really runs them side by side.
        if self.pretend_seconds:
            done = [(delegate(self.client, call), self.pretend_seconds[call.input["area"]]) for call in calls]
        else:
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=8) as pool:
                done = list(pool.map(self.timed, calls))
        seconds = [s for _, s in done]
        clock = "simulated clock" if self.pretend_seconds else "measured"
        self.log(f"[4]   {clock}: {sum(seconds):.0f} s in a row, {max(seconds):.0f} s side by side (the slowest one)")
        return done

    def timed(self, call) -> tuple[dict, float]:
        start = time.perf_counter()
        return delegate(self.client, call), time.perf_counter() - start


def research(client, log=quiet, pretend_seconds: dict | None = None) -> tuple[Answer, list[str]]:
    """Answer the question. Also returns the areas that no subagent finished."""
    # Step 1: Ask for subtopics across the whole question, all in one reply, each with its own slice.
    areas = "; ".join(f"{name} ({about})" for name, about in AREAS.items())
    request = f"{QUESTION}\nCover every area: {areas}. Start all the subagents in one reply."
    log(f"[1] question: {QUESTION}")
    log(f"[1] areas to cover: {', '.join(AREAS)}")

    team = ParallelResearch(client, log, pretend_seconds)
    answer = run_coordinator(client, request, system=SYSTEM, tool=AGENT, run_calls=team.run_calls)

    # Step 6: The coordinator answers from the subagents' findings. Nothing forces Claude to delegate, so code
    # compares the finished areas with the list and says which ones the answer has no research behind.
    not_researched = [area for area in AREAS if area not in team.covered]
    log(f"[6] answer: {answer.text}")
    log(f"[6] areas without research: {', '.join(not_researched) or 'none'}")
    return answer, not_researched


def main() -> None:
    from claude_env import LIVE, get_client
    from demo import narrow_plan
    from demo.terminal import narrow
    from explain import explained

    say = narrow(explained({
        1: "If a broad question is split too narrowly, the report misses whole areas. So the request lists every area to cover.",
        2: "Code checks the plan before paying for it. If an area is missing, nothing starts and Claude has to plan again.",
        3: "The plan covers every area. Each subagent has its own part and needs nothing from the others, so all can start now.",
        4: "Side by side, the wait is as long as the slowest subagent. One after the other, all the times add up.",
        5: "Every call gets its own result, matched by id. An area counts as covered only if its subagent finished.",
        6: "The answer may sound complete, so code compares the finished areas with the list and names any without research.",
    }))
    research(get_client(narrow_plan.SCRIPT), say, None if LIVE else narrow_plan.SECONDS)


if __name__ == "__main__":
    main()
