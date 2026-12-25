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

# One call's result with the seconds it took: (tool_result, 38).
TimedResult = tuple[dict, float]

# One of those for each call of a reply, in the order of the calls.
TimedResults = list[TimedResult]

# The coordinator's Answer and the areas no finished subagent covered: (Answer(...), ["cost"]).
AnswerAndGaps = tuple[Answer, list[str]]


class ParallelResearch:
    """Takes all Agent calls of one reply: checks the plan, runs it side by side, remembers what is covered."""

    def __init__(self, client, log=quiet, pretend_seconds: dict | None = None):
        self.client, self.log = client, log
        self.pretend_seconds = pretend_seconds  # area -> seconds, for a run without threads
        self.covered: set[str] = set()

    # run_calls(): takes all the Agent calls of one reply, checks the plan, runs it and gives back one result for each call.
    #   def run_calls(...)  makes a function with this name; the
    #                       coordinator's loop calls it once per reply
    #   self                the ParallelResearch object: it keeps covered
    #   calls: list         input: the Agent calls of one reply, 3 at first
    #   -> list[dict]       returns one tool_result for each call
    def run_calls(self, calls: list) -> list[dict]:
        # We read the area each call names in its input: ["greenery", "greenery", "greenery"] for the first plan.
        #   [... for call in calls]  a short for loop: one per call
        #   call.input["area"]       the area a call names: "greenery"
        areas = [call.input["area"] for call in calls]

        # We log how many Agent calls the reply has and the areas they name: "[2] the reply has 3 Agent calls: greenery, greenery, greenery".
        #   len(calls)        how many calls: 3
        #   ', '.join(areas)  the areas in one text: "greenery, ..."
        self.log(f"[2] the reply has {len(calls)} Agent calls: {', '.join(areas)}")

        #   Good practice: check in code that the coordinator's plan covers every area the question needs before any subagent starts, because the answer of a narrow plan still sounds complete.

        #   Bad practice: starting whatever subagents the coordinator asks for: a plan with every subagent on one area still runs and costs money, and the other areas get no research.

        # Step 2:

        # We join the areas already covered and the areas of this reply into one set (`|` joins two sets): {"greenery"} for the first plan.
        #   self.covered  the areas finished in an earlier reply
        #   set(areas)    this reply's areas, each once
        #   ... | ...     a new set with the areas of both
        covered_or_planned = self.covered | set(areas)

        # We start an empty list, missing, for the areas that nobody covers yet.
        missing = []

        # We go through every area of AREAS in its order: "greenery", "buildings", "streets", "people", "cost".
        for area in AREAS:
            # If the area is neither covered already nor in this reply, we add it to missing.
            if area not in covered_or_planned:
                missing.append(area)

        # If any area is missing (the list is not empty), no subagent starts.
        if missing:
            # We log that the calls are held back, and the areas that have no subtopic: "buildings, streets, people, cost".
            self.log(f"[2]   held back, no subtopic for: {', '.join(missing)}")

            # We write a note that names the missing areas and asks for these calls again, with the missing ones, in one reply.
            #   f"..." "..."        two texts side by side make one text
            #   ', '.join(missing)  the missing areas: "buildings, ..."
            note = (f"Not started: no subtopic covers {', '.join(missing)}. Send these calls again together with the "
                    "missing ones, in one reply.")

            # We return, for every call, a failed tool_result that carries the note; no subagent has started.
            #   [... for call in calls]  a short for loop: one per call
            #   tool_result(...)         a result with the call's id
            #   failed=True              marked is_error
            return [tool_result(call, note, failed=True) for call in calls]

        #   Good practice: give each subagent its own clearly named slice of the topic, and start the subagents that don't depend on each other at the same time.

        #   Bad practice: vague briefs such as "research cooling" for every subagent: they search the same pages twice, and the run takes as long as all of them one after another.

        # Step 3:

        # For each call, in their order, we log its area, subagent_type and description: "[3]   greenery: web-search, Trees and air temperature".
        for call in calls:
            self.log(f"[3]   {call.input['area']}: {call.input['subagent_type']}, {call.input['description']}")

        # We run all the calls with self.side_by_side(calls); done holds each result with the seconds it took.
        done = self.side_by_side(calls)

        #   Good practice: send back one result for every Agent call, all in the next message, each tied to its call's id, and count an area as covered only if its subagent finished.

        #   Bad practice: leaving a call without its result makes the API refuse the next request; counting an area whose subagent stopped early hides a gap.

        # Step 5:

        # We keep the result of each pair in done and drop its seconds.
        #   [... for result, _ in done]  a short for loop over the pairs
        #   _                            the seconds, which we don't use
        results = [result for result, _ in done]

        # We start an empty set, finished_areas, for the areas whose subagent finished.
        finished_areas = set()

        # We go through each area together with its result (zip pairs them, in the order of the calls).
        for area, result in zip(areas, results):
            # If the result has no is_error, the subagent finished, so its area goes into finished_areas; a subagent that stopped early covers nothing.
            if not result["is_error"]:
                finished_areas.add(area)

        # We add the finished areas to self.covered (`|=` adds the items of one set to another).
        self.covered |= finished_areas

        # We log that all the results go back in one message: "[5]   5 results sent back in 1 message".
        self.log(f"[5]   {len(results)} results sent back in 1 message")

        # We return the results, one for each call, in the order of the calls.
        return results

    #   Good practice: let the model put several Agent calls in one reply and run them side by side, so the wait is the slowest subagent, not all of them added up.

    #   Bad practice: running independent subagents one after another: in the scripted run five of them take 160 s in a row instead of 45 s side by side.

    # side_by_side(): runs all the calls at the same time (with --live) or with pretended times (scripted) and gives back each result with its seconds.
    #   def side_by_side(...)  makes a function with this name; run_calls()
    #                          above calls it
    #   self                   the ParallelResearch object: client, times
    #   calls: list            input: the Agent calls of one reply, 5 here
    #   -> TimedResults        returns (result, seconds) pairs: (..., 38)
    def side_by_side(self, calls: list) -> TimedResults:
        # Step 4:

        # In the scripted run (pretend_seconds is set), we run each call with delegate() and pair its result with its area's pretended seconds: 38 for "greenery".
        #   [(..., ...) for ...]       a short for loop: a pair per call
        #   delegate(...)              runs the subagent: its result
        #   self.pretend_seconds[...]  the seconds of its area
        if self.pretend_seconds:
            done = [(delegate(self.client, call), self.pretend_seconds[call.input["area"]]) for call in calls]
        else:
            # With --live we import ThreadPoolExecutor, which runs a function on several threads at the same time.
            from concurrent.futures import ThreadPoolExecutor

            # The with block opens a pool of up to 8 threads; in it, pool.map() runs self.timed(call), which measures each call's seconds, for every call at once.
            #   max_workers=8                at most 8 threads
            #   pool.map(self.timed, calls)  timed(call) on the threads
            #   list(...)                    waits for them all
            with ThreadPoolExecutor(max_workers=8) as pool:
                done = list(pool.map(self.timed, calls))

        # We take the seconds out of each pair in done: [38, 31, 45, 27, 19] in the scripted run.
        #   [s for _, s in done]  a short for loop; `_` is the result
        seconds = [s for _, s in done]

        # If pretend_seconds is set (the scripted run), we label the times "simulated clock".
        if self.pretend_seconds:
            clock = "simulated clock"
        else:
            # If not (the run with --live), we label them "measured".
            clock = "measured"

        # We log the times added up (one after the other) and the slowest one (side by side): "160 s in a row, 45 s side by side".
        #   sum(seconds)  all the seconds added up: 160
        #   max(seconds)  the largest of them: 45
        #   :.0f          prints the number as whole seconds
        self.log(f"[4]   {clock}: {sum(seconds):.0f} s in a row, {max(seconds):.0f} s side by side (the slowest one)")

        # We return each result with its seconds.
        return done

    def timed(self, call) -> tuple[dict, float]:
        start = time.perf_counter()
        return delegate(self.client, call), time.perf_counter() - start


#   Good practice: name every area a broad question must cover in the coordinator's request, and ask for all subagents in one reply; left alone, the model may split it too narrowly.

#   Bad practice: passing on only the bare question, such as "how do cities cut heat in summer?": the model may split it into tree topics only, and roofs, people and cost get no research.

# research(): has the coordinator answer QUESTION and also gives back the areas that no finished subagent covered.
#   def research(...)             makes a function with this name; main()
#                                 below and tests/test_decompose.py call it
#   client                        the connection to the model
#   log=quiet                     where the log goes; quiet: nowhere
#   pretend_seconds: dict | None  input: seconds per area, {"greenery": 38}
#   = None                        when it is left out: measured times
#   -> AnswerAndGaps              returns the Answer and the areas without
#                                 research: (Answer(...), [])
def research(client, log=quiet, pretend_seconds: dict | None = None) -> AnswerAndGaps:
    # Step 1:

    # We write each area of AREAS with what it is about and join them with "; ": "greenery (trees and parks); buildings (roofs and homes); ...".
    #   AREAS.items()                   each area with what it is about
    #   f"{name} ({about})" for ... in  a short for loop: one text per area
    #   "; ".join(...)                  one text, with "; " between them
    areas = "; ".join(f"{name} ({about})" for name, about in AREAS.items())

    # An f-string builds the request: QUESTION, then every area to cover, then the order to start all the subagents in one reply.
    request = f"{QUESTION}\nCover every area: {areas}. Start all the subagents in one reply."

    # We log the question.
    log(f"[1] question: {QUESTION}")

    # We log the areas a complete plan must cover: "greenery, buildings, streets, people, cost" (join puts the names of AREAS in one text).
    log(f"[1] areas to cover: {', '.join(AREAS)}")

    # We make team, a ParallelResearch object that will take the Agent calls of every reply.
    team = ParallelResearch(client, log, pretend_seconds)

    # run_coordinator() runs the coordinator with SYSTEM and the AGENT tool; run_calls=team.run_calls checks each plan before a subagent starts.
    #   system=SYSTEM             the coordinator's system prompt
    #   tool=AGENT                its one tool: Agent, with an area field
    #   run_calls=team.run_calls  gets all Agent calls of one reply
    answer = run_coordinator(client, request, system=SYSTEM, tool=AGENT, run_calls=team.run_calls)

    #   Good practice: list in code, next to the answer, every area no finished subagent covered, because the tone of the answer never shows a gap.

    #   Bad practice: publishing the coordinator's smooth answer as it is: when one subagent stopped early, nothing in the text says that area has no research.

    # Step 6:

    # We start an empty list, not_researched, for the areas that no finished subagent covered.
    not_researched = []

    # We go through every area of AREAS in its order.
    for area in AREAS:
        # If the area is not in team.covered, we add it to not_researched.
        if area not in team.covered:
            not_researched.append(area)

    # We log the answer's text.
    log(f"[6] answer: {answer.text}")

    # We log the areas without research next to it, so a gap shows even when the answer reads as complete: "[6] areas without research: none".
    #   ', '.join(not_researched)  the areas in one text; "" for none
    #   ... or 'none'              gives "none" when that text is empty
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
