"""
C3.5 · Four searches in one reply, and no report with an open gap
Domain 1 · Agentic Architecture & Orchestration (27%)

WHAT THE EXAM TESTS
  - Several Task calls in ONE coordinator reply start the subagents at
    the same time. One call per reply runs them one after the other.
    (Today the tool is named Agent; Task still works as an alias.)
  - Side by side, independent searches are done when the slowest one is.
    In turn, each one adds its own time.
  - The coordinator reads the synthesis for gaps, sends searches for
    just these gaps, and runs synthesis again before it publishes.

KEY IDEAS
  - Ask of every subagent: does it need the result of another one? If
    not, it belongs in the same reply. Synthesis does, a search doesn't.
  - Only the coordinator sees all results, so closing a gap is its job.
  - Distractor: "give the searches a faster model". Wrong as the fix:
    each one gets shorter, but they still wait for each other.
  - Distractor: "publish with the note about the gap". Wrong while
    nobody has searched for it: one search may close it.
  - Distractor: "start the whole research again when a region is
    missing". Wrong: it pays again for work that is done.

RUN
  python -m coordinator.research          scripted replies, no key
  python -m coordinator.research --live   real Claude (key in .env)
"""

from __future__ import annotations

import json

from backend import library, website
from claude_env import MODEL
from coordinator.clock import PretendClock, Row, minutes
from coordinator.coverage import Brief, Coverage
from coordinator.spawning import SEARCH, held_back, tools
from subagents.runner import Result, system_prompt
from subagents.search import search
from subagents.synthesis import synthesize

MAX_ROUNDS = 15  # safety net only


def quiet(line: str) -> None:
    """The default log: say nothing."""


def sources_in(report: dict) -> set[str]:
    return {source for statement in report["statements"] for source in statement["source_ids"]}


class Research:
    """One research request, from the first search to the published report."""

    def __init__(self, client, brief: Brief, clock: PretendClock, log=quiet):
        self.client, self.brief, self.clock, self.log = client, brief, clock, log
        self.coverage = Coverage(brief)
        self.published: dict | None = None
        self.replies = 0  # replies of the coordinator with Agent calls

    def instructions(self) -> str:
        return system_prompt("research-coordinator")

    def run(self) -> dict | None:
        """The coordinator's loop. Returns what was published, or None."""
        areas = "\n".join(f"- {name}: {about}" for name, about in self.brief.areas.items())
        messages = [{"role": "user", "content": (
            f"Research request: {self.brief.topic}\n\nThe areas of the report:\n{areas}\n\n"
            f"It needs sources from each of these regions: {', '.join(self.brief.regions)}")}]
        request = {"model": MODEL, "max_tokens": 16000, "system": self.instructions(), "tools": tools(self.brief)}
        reminded = False
        for _ in range(MAX_ROUNDS):
            response = self.client.messages.create(**request, messages=messages)
            if response.content:
                messages.append({"role": "assistant", "content": response.content})
            if response.stop_reason == "tool_use":
                # All results of one reply go back in ONE message. The docs warn: a message of its own for each result
                # teaches Claude not to send several calls in a reply.
                messages.append({"role": "user", "content": self.run_calls([b for b in response.content if b.type == "tool_use"])})
                if self.published:
                    break
                continue
            if response.stop_reason != "end_turn" or reminded:
                break
            reminded = True
            messages.append({"role": "user", "content": f"The report is not published: {self.not_yet() or 'call publish_report'}."})
        return self.published

    def run_calls(self, blocks: list) -> list[dict]:
        """All tool calls of one reply. Each one gets a result with its id, whether it ran or not."""
        calls = [b for b in blocks if b.name == "Agent"]
        reasons = self.held_back(calls)
        self.report_start(calls, reasons)
        answers = {call_id: ({"error": why}, True) for call_id, why in reasons.items()}
        answers |= self.start([c for c in calls if c.id not in reasons])
        for block in blocks:
            if block.name == "publish_report":
                answers[block.id] = self.publish(too_early=bool(calls))
            elif block.name != "Agent":
                answers[block.id] = {"error": f"no tool called {block.name}"}, True
        return [{"type": "tool_result", "tool_use_id": b.id, "content": json.dumps(answers[b.id][0]),
                 "is_error": answers[b.id][1]} for b in blocks]

    def start(self, calls: list) -> dict[str, tuple[dict, bool]]:
        """Run these subagents side by side. Returns call id -> what the coordinator gets, and whether it is an error."""
        def work(call) -> Result:
            if call.input["subagent_type"] == SEARCH:
                return search(self.client, call.input["prompt"], call.input["covers"])
            return synthesize(self.client, call.input["prompt"], self.brief, self.coverage.findings)

        def name(call) -> str:
            return call.input["covers"] if call.input["subagent_type"] == SEARCH else "synthesis"

        results = self.clock.together([(name(call), lambda call=call: work(call)) for call in calls])
        self.report_time(self.clock.rows[len(self.clock.rows) - len(calls):] if calls else [])
        return {call.id: self.take(name(call), result) for call, result in zip(calls, results)}

    def take(self, name: str, result: Result) -> tuple[dict, bool]:
        """Keep one result, and make the answer for the coordinator."""
        if name != "synthesis":
            self.coverage.take_findings(name, result.findings, result.stopped)
        elif result.report:
            self.coverage.take_report(result.report)
            self.report_draft(result.report)
        if result.stopped:
            self.log(f"    {name} stopped early: {result.stopped}")
            return {"error": f"no result: {result.stopped}. You can start it again"}, True
        return result.report or {"covers": name, "findings": result.findings or "searched, nothing found"}, False

    def publish(self, too_early: bool) -> tuple[dict, bool]:
        """Publish the last draft, or say what has to come first."""
        why_not = ("the subagents of this same reply have only just started: read their results first" if too_early
                   else "it is out already" if self.published else self.not_yet())
        if why_not or not self.coverage.report:
            self.log("[6] publish_report: NOT YET")
            self.log(f"[6]   {why_not}")
            return {"error": f"Not published: {why_not or 'there is no report'}"}, True
        # Step 8: What goes out can be checked: each statement names its sources, and `coverage` says for each area and
        # region how many sources there are, or that a search found nothing. main() reads it back from the website.
        self.published = website.publish({
            "topic": self.brief.topic, **self.coverage.report, "minutes": minutes(self.clock.elapsed()),
            "coverage": {name: self.coverage.state(name) for name in self.brief.needs}})
        self.report_published()
        return {"published": True}, False

    # --- the two checks, and what the run prints. The team before the fix has its own (coordinator/before.py)

    def held_back(self, calls: list) -> dict[str, str]:
        return held_back(calls, self.coverage)

    def not_yet(self) -> str:
        return self.coverage.not_yet()

    def report_start(self, calls: list, reasons: dict[str, str]) -> None:
        self.replies += bool(calls)
        searches = [c for c in calls if c.id not in reasons and c.input["subagent_type"] == SEARCH]
        if searches and self.coverage.report:
            # Step 7: The gap gets a search of its own, with a narrow task. The findings of the first searches stay in
            # self.coverage, so they are neither searched nor paid for again. Synthesis then gets the old and the new.
            names = ", ".join(c.input["covers"] for c in searches)
            self.log(f"[7] reply {self.replies}, a search for {names} only. {len(self.coverage.findings)} findings are kept")
        elif calls:
            asked = f"reply {self.replies}, {len(calls)} Agent call{'s' if len(calls) > 1 else ''}"
            self.log(f"[3] {asked}: {'start' if len(reasons) < len(calls) else 'HELD BACK'}")
        for why in dict.fromkeys(reasons.values()):
            self.log(f"[3]   {why}")

    def report_time(self, rows: list[Row]) -> None:
        for row in rows:
            self.log(f"[4] {self.clock.bar(row)}")
        if len(rows) > 1:
            together = max(row.end for row in rows) - min(row.start for row in rows)
            self.log(f"[4] together: {minutes(together)}. In turn: {minutes(sum(row.seconds for row in rows))}")

    def report_draft(self, report: dict) -> None:
        self.log(f"[5] the draft: {len(report['statements'])} statements, {len(report['coverage_gaps'])} gap(s) named")
        for gap in report["coverage_gaps"]:
            self.log(f"[5]   {gap['missing']}: {gap['note']}")
        self.log(f"[5]   needs a search now: {', '.join(self.coverage.open) or 'nothing'}")

    def report_published(self) -> None:
        self.log(f"[6] publish_report: published at {self.published['minutes']}")


def main() -> None:
    import textwrap

    from claude_env import LIVE, get_client
    from coordinator.before import Before
    from coordinator.clock import RealClock
    from demo import scripted_claude as demo
    from explain import explained

    say = explained({
        1: "One search per reply: each one waits for the one before, and none needs its result.",
        2: "The report names its own gap. It goes out before anybody acts on that.",
        3: "Code reads the reply before it runs: every search that is due has to be in it.",
        4: "What starts in one reply runs side by side. The slowest one sets the time.",
        5: "Gaps come in a field of their own. Code also counts the sources of each area and region.",
        6: "Nothing goes out while a gap needs a search, or while the report is older than a finding.",
        7: "Only the gap gets a new search. What was found before is kept, not searched again.",
        8: "The proof is in what was published: when it went out, and which sources it uses.",
    })

    def show(text: str) -> None:
        """Print each line of a text, wrapped for a narrow terminal. The bars of the chart are never cut."""
        for line in text.splitlines():
            say(line if line.endswith("=") else textwrap.fill(line, 60, subsequent_indent=" " * 6, break_on_hyphens=False))

    done: dict[str, Research] = {}
    show(f"request: {demo.BRIEF.topic}")
    if not LIVE:  # the problem first: the team before the fix, on scripted replies
        print("the times are pretend seconds: nobody waits here")
        print("\nBEFORE: one search per reply, published with a gap")
        done["before"] = Before(get_client(demo.before()), demo.BRIEF, PretendClock(), show)
        done["before"].run()
        print("\nAFTER: all searches in one reply, gaps closed first")
    done["after"] = Research(get_client(demo.after()), demo.BRIEF, RealClock() if LIVE else PretendClock(), show)
    done["after"].run()

    print()
    if not all(team.published for team in done.values()):
        show("[8] nothing was published: the run ended before the report was ready")
        return
    show("[8] what is on the website  " + "".join(f"{when:>8}" for when in done))
    searched = [max(min(row.end for row in team.clock.rows if row.name == area) for area in demo.BRIEF.areas)
                for team in done.values()]
    table = {"all areas searched at": [minutes(end) for end in searched],
             "published at": [report["minutes"] for report in website.PUBLISHED]}
    for region in demo.BRIEF.regions:  # counted from the published text, not from what the team says about it
        table[f"sources from the {region}"] = [sum(library.SOURCES[i]["region"] == region for i in sources_in(report))
                                               for report in website.PUBLISHED]
    for name, values in table.items():
        print(f"    {name:<24}" + "".join(f"{value:>8}" for value in values))
    for when, report in zip(done, website.PUBLISHED):
        show(f"    EU, {when}: {report['coverage']['EU']}")


if __name__ == "__main__":
    main()
