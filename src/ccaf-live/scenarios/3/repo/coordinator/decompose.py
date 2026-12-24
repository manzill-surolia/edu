"""
Cover the whole question, then research it in parallel.

The coordinator splits the question into one subtopic per area.
  - Code holds the work back until every area has a subtopic.
  - Then all the subagents of one reply run side by side.

Run:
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

    # We define run_calls(): it takes all the Agent calls of one reply and returns one result for each (-> list[dict]).
    def run_calls(self, calls: list) -> list[dict]:
        # We read the area each call names in its input (the brackets are a short for loop).
        areas = [call.input["area"] for call in calls]

        # We log how many Agent calls the reply has and, with join, the areas they name.
        self.log(f"[2] the reply has {len(calls)} Agent calls: {', '.join(areas)}")

        #   Good practice: check in code that the coordinator's plan covers every area the question needs before any subagent starts, because the answer of a narrow plan still sounds complete.

        #   Bad practice: starting whatever subagents the coordinator asks for: a plan with every subagent on one area still runs and costs money, and the other areas get no research.

        # Step 2:

        # We keep every area of AREAS that is neither covered already nor in this reply (`|` joins the two sets).
        missing = [area for area in AREAS if area not in self.covered | set(areas)]

        # If any area is missing (the list is not empty), no subagent starts.
        if missing:
            # We log that the calls are held back, and the areas that have no subtopic.
            self.log(f"[2]   held back, no subtopic for: {', '.join(missing)}")

            # We write a note that names the missing areas and asks for these calls again, with the missing ones, in one reply.
            note = (f"Not started: no subtopic covers {', '.join(missing)}. Send these calls again together with the "
                    "missing ones, in one reply.")

            # We return, for every call, tool_result(call, note, failed=True): a failed result that carries the note (the brackets are a short for loop).
            return [tool_result(call, note, failed=True) for call in calls]

        #   Good practice: give each subagent its own clearly named slice of the topic, and start the subagents that don't depend on each other at the same time.

        #   Bad practice: vague briefs such as "research cooling" for every subagent: they search the same pages twice, and the run takes as long as all of them one after another.

        # Step 3:

        # For each call we log its area, its subagent_type and its description.
        for call in calls:
            self.log(f"[3]   {call.input['area']}: {call.input['subagent_type']}, {call.input['description']}")

        # self.side_by_side(calls) runs them all and returns each result with the seconds it took.
        done = self.side_by_side(calls)

        #   Good practice: send back one result for every Agent call, all in the next message, each tied to its call's id, and count an area as covered only if its subagent finished.

        #   Bad practice: leaving a call without its result makes the API refuse the next request; counting an area whose subagent stopped early hides a gap.

        # Step 5:

        # We keep the result of each pair in done and drop its seconds (`_` is a name for a value we don't use).
        results = [result for result, _ in done]

        # zip pairs each area with its result; an area joins self.covered (`|=` adds to the set) only when its result has no is_error, so a subagent that stopped early covers nothing.
        self.covered |= {area for area, result in zip(areas, results) if not result["is_error"]}

        # We log that all the results go back in one message.
        self.log(f"[5]   {len(results)} results sent back in 1 message")

        # We return the results, one for each call, in the order of the calls.
        return results

    #   Good practice: let the model put several Agent calls in one reply and run them side by side, so the wait is the slowest subagent, not all of them added up.

    #   Bad practice: running independent subagents one after another: in the scripted run five of them take 160 s in a row instead of 45 s side by side.

    # We define side_by_side(): it runs all the calls (at the same time with --live, with pretended times in the scripted run) and returns each result with its seconds (-> list[tuple[dict, float]]).
    def side_by_side(self, calls: list) -> list[tuple[dict, float]]:
        # Step 4:

        # In the scripted run (pretend_seconds is set), we run each call with delegate(self.client, call) and pair its result with its area's pretended seconds.
        if self.pretend_seconds:
            done = [(delegate(self.client, call), self.pretend_seconds[call.input["area"]]) for call in calls]
        else:
            # With --live we import ThreadPoolExecutor, which runs a function on several threads at the same time.
            from concurrent.futures import ThreadPoolExecutor

            # The with block opens a pool of up to 8 threads (max_workers=8); pool.map(self.timed, calls) runs timed(call), which measures each call's seconds, for every call at once; list() waits for all.
            with ThreadPoolExecutor(max_workers=8) as pool:
                done = list(pool.map(self.timed, calls))

        # We take the seconds out of each pair in done (the brackets are a short for loop).
        seconds = [s for _, s in done]

        # We pick the label clock: "simulated clock" in the scripted run, "measured" with --live (`if … else` picks one).
        clock = "simulated clock" if self.pretend_seconds else "measured"

        # We log the times added up with sum() (one after the other) and the slowest one with max() (side by side); `:.0f` prints whole seconds.
        self.log(f"[4]   {clock}: {sum(seconds):.0f} s in a row, {max(seconds):.0f} s side by side (the slowest one)")

        # We return each result with its seconds.
        return done

    def timed(self, call) -> tuple[dict, float]:
        start = time.perf_counter()
        return delegate(self.client, call), time.perf_counter() - start


#   Good practice: name every area a broad question must cover in the coordinator's request, and ask for all subagents in one reply; left alone, the model may split it too narrowly.

#   Bad practice: passing on only the bare question, such as "how do cities cut heat in summer?": the model may split it into tree topics only, and roofs, people and cost get no research.

# We define research(): it answers the question and also returns the areas that no subagent finished (-> tuple[Answer, list[str]]).
def research(client, log=quiet, pretend_seconds: dict | None = None) -> tuple[Answer, list[str]]:
    # Step 1:

    # We write each area of AREAS with what it is about, e.g. "greenery (trees and parks)", and join them with "; ".
    areas = "; ".join(f"{name} ({about})" for name, about in AREAS.items())

    # An f-string builds the request: QUESTION, then every area to cover, then the order to start all the subagents in one reply.
    request = f"{QUESTION}\nCover every area: {areas}. Start all the subagents in one reply."

    # We log the question.
    log(f"[1] question: {QUESTION}")

    # We log, with join, the areas a complete plan must cover.
    log(f"[1] areas to cover: {', '.join(AREAS)}")

    # We make team, a ParallelResearch(client, log, pretend_seconds) object that will take the Agent calls of every reply.
    team = ParallelResearch(client, log, pretend_seconds)

    # run_coordinator() runs the coordinator with SYSTEM and the AGENT tool; run_calls=team.run_calls checks each plan before a subagent starts.
    answer = run_coordinator(client, request, system=SYSTEM, tool=AGENT, run_calls=team.run_calls)

    #   Good practice: list in code, next to the answer, every area no finished subagent covered, because the tone of the answer never shows a gap.

    #   Bad practice: publishing the coordinator's smooth answer as it is: when one subagent stopped early, nothing in the text says that area has no research.

    # Step 6:

    # We keep every area of AREAS that is not in team.covered: the areas no finished subagent covered.
    not_researched = [area for area in AREAS if area not in team.covered]

    # We log the answer's text.
    log(f"[6] answer: {answer.text}")

    # We log that list next to it, or "none" when it is empty (`or` gives "none" for an empty text), so a gap shows even when the answer reads as complete.
    log(f"[6] areas without research: {', '.join(not_researched) or 'none'}")

    # We return the answer and the areas without research.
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
