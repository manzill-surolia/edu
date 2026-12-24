"""
Four searches in one reply, and no report with an open gap.

The coordinator starts all searches at once, then synthesis writes.
  - Code holds back a reply that leaves a search out.
  - Code publishes nothing while a gap still needs a search.

Run:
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
                # All results of one reply go back in ONE message.
                # The docs warn: a message of its own for each result
                #   teaches Claude not to send several calls in a reply.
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

    # We define publish(): it publishes the last draft, or says what has to come first, as the tool's result and whether it is an error (-> tuple[dict, bool]).
    def publish(self, too_early: bool) -> tuple[dict, bool]:
        # why_not is the reason to wait: subagents of the same reply just started (too_early), the report is out already, or self.not_yet() names one.
        why_not = ("the subagents of this same reply have only just started: read their results first" if too_early
                   else "it is out already" if self.published else self.not_yet())

        # If there is a reason, or synthesis has written no draft yet, nothing is published.
        if why_not or not self.coverage.report:
            # We log NOT YET.
            self.log("[6] publish_report: NOT YET")

            # We log the reason on the next line.
            self.log(f"[6]   {why_not}")

            # The coordinator gets an error that says why, or "there is no report".
            return {"error": f"Not published: {why_not or 'there is no report'}"}, True

        #   Good practice: publish a report with when it was made and how many sources back each area, so a reader can check its coverage instead of trusting it.

        #   Bad practice: publishing the model's text alone: a report with no source for one region looks just as complete as one with sources everywhere.

        # Step 8:

        # website.publish() puts out the topic, the draft (`**` copies its keys into this dict), the time on the clock (minutes) and self.coverage.state() of every area and region.
        self.published = website.publish({
            "topic": self.brief.topic, **self.coverage.report, "minutes": minutes(self.clock.elapsed()),
            "coverage": {name: self.coverage.state(name) for name in self.brief.needs}})

        # report_published() prints when it went out; main() reads the page back from the website for its table.
        self.report_published()

        # The tool result says that the report is out; self.published is set now, so Research.run() ends its loop.
        return {"published": True}, False

    # --- the two checks, and what the run prints. The team before the fix has its own (coordinator/before.py)

    def held_back(self, calls: list) -> dict[str, str]:
        return held_back(calls, self.coverage)

    def not_yet(self) -> str:
        return self.coverage.not_yet()

    # We define report_start(): it prints what happened to the Agent calls of one reply: started, held back, or a search for a gap (-> None, it returns nothing).
    def report_start(self, calls: list, reasons: dict[str, str]) -> None:
        # A reply with Agent calls adds 1 to self.replies (True counts as 1).
        self.replies += bool(calls)

        # searches keeps the search calls that start (no reason in reasons).
        searches = [c for c in calls if c.id not in reasons and c.input["subagent_type"] == SEARCH]

        # Searches that start after a draft exists (self.coverage.report) are searches for a gap.
        if searches and self.coverage.report:
            #   Good practice: send each gap a narrow search of its own with targeted queries, and keep the earlier findings, so nothing already found is searched or paid for again.

            #   Bad practice: rerunning the whole research for one gap: every area is searched again, and the broad queries that missed the gap the first time miss it again.

            # Step 7:

            # names joins what those searches cover, with commas.
            names = ", ".join(c.input["covers"] for c in searches)

            # self.coverage.findings keeps the findings from before, and synthesize() gets them again with the new ones; we log how many are kept.
            self.log(f"[7] reply {self.replies}, a search for {names} only. {len(self.coverage.findings)} findings are kept")
        elif calls:
            # Any other reply with calls: asked names the reply and its number of Agent calls (the "s" only for more than one).
            asked = f"reply {self.replies}, {len(calls)} Agent call{'s' if len(calls) > 1 else ''}"

            # It is reported as started, or HELD BACK when held_back() stopped all its calls.
            self.log(f"[3] {asked}: {'start' if len(reasons) < len(calls) else 'HELD BACK'}")

        # Each reason why a call was held back is printed once (dict.fromkeys drops the repeats).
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
    searched = []
    # For each team: when each area's first search ended (min of its rows' end), then the latest of those (max).
    for team in done.values():
        first_ends = []
        for area in demo.BRIEF.areas:
            first_ends.append(min(row.end for row in team.clock.rows if row.name == area))
        searched.append(max(first_ends))
    table = {"all areas searched at": [minutes(end) for end in searched],
             "published at": [report["minutes"] for report in website.PUBLISHED]}
    for region in demo.BRIEF.regions:  # counted from the published text, not from what the team says about it
        counts = []
        # For each published report, count the sources_in(report) whose region in library.SOURCES is this region.
        for report in website.PUBLISHED:
            counts.append(sum(library.SOURCES[i]["region"] == region for i in sources_in(report)))
        table[f"sources from the {region}"] = counts
    for name, values in table.items():
        print(f"    {name:<24}" + "".join(f"{value:>8}" for value in values))
    for when, report in zip(done, website.PUBLISHED):
        show(f"    EU, {when}: {report['coverage']['EU']}")


if __name__ == "__main__":
    main()
