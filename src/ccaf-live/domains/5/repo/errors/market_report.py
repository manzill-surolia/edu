"""
D5.3 · Errors go up with the results, and the report names its gaps
Domain 5 · Context Management & Reliability (15%)

WHAT THE EXAM TESTS
  - An error that goes up names its category, what was tried, whether
    the same call can help, partial results and alternatives.
  - "The source gave no answer" is an error. "The source answered, and
    there is nothing" is a result. They must never look the same.
  - Subagents repair transient errors themselves. Only what they can't
    solve goes to the coordinator, together with what they did find.
  - The final text says which areas are well covered and which have
    gaps because a source could not be read.

KEY IDEAS
  - The coordinator can only choose well if it knows what happened:
    split a long document, correct a query, or ask a person.
  - Distractor: "return an empty list as a success, so the report can
    go on". Wrong: the report then says that nothing exists.
  - Distractor: "stop everything when one subagent fails". Wrong: the
    results of all the others are thrown away.
  - Distractor: "repeat every failed call with longer and longer
    waits". Wrong: a missing permission doesn't come with time.
  - Distractor: "write the error to a log, and send only the results
    on". Wrong: whoever reads the report doesn't read the log.

RUN
  python -m errors.market_report          scripted replies, no key
  python -m errors.market_report --live   real Claude (key in .env)
"""

from __future__ import annotations

import json

from agent.loop import run_agent
from backend import bank, customers
from context.case_facts import quiet
from errors.coverage import Area, write_report
from errors.error_form import CATEGORIES
from errors.subagents import TEAM, run_subagent
from escalation.handover import as_text
from tools.bank_tools import fail, tool
from tools.desk_tools import choose

MOST_STARTS = 3  # subagents for one area. Then the report is written with what there is

COORDINATOR = f"""You coordinate the research for a report of Reedmoor Bank, a small bank. The question has several areas. Start one \
subagent for each area, all of them in one reply:
{chr(10).join(f"- {who} {subagent.does}" for who, subagent in TEAM.items())}

Each result has a status, the findings, the calls that were answered, and the errors. "nothing found" is an answer. An error is \
not: nobody knows then what the source holds. What to do depends on its category:
{chr(10).join(f"- {name}: {category.for_coordinator}" for name, category in CATEGORIES.items())}

Never replace a missing answer by figures from somewhere else. When nothing more can be found out now, answer with one sentence. The \
report is written after that, from the results."""


class MarketReport:
    """One question with several areas, from the first subagent to the report."""

    def __init__(self, client, questions: dict[str, str], log=quiet, wait=quiet):
        self.client, self.log, self.wait = client, log, wait
        self.areas = {name: Area(name, question) for name, question in questions.items()}
        self.starts = dict.fromkeys(questions, 0)
        self.given_up: dict[str, dict] = {}  # call -> its error. Nobody asks this source the same thing again
        self.notes: dict[str, str] = {}  # call -> the number of the note that a person got
        start = tool("start_subagent", "Give one task to one subagent. Returns what the area rests on now, and its errors.",
                     subagent="Who does it", area="The area of the question", task="What exactly to look up. The subagent knows only this "
                     "task and the area's question")
        self.tools = [choose(choose(start, "subagent", [*TEAM]), "area", [*questions])]

    def call_tool(self, name: str, args: dict) -> dict:
        who, where, task = (args.get(field) for field in ("subagent", "area", "task"))
        if name != "start_subagent" or not isinstance(task, str) or not task.strip() or str(who) not in TEAM or str(where) not in self.areas:
            return fail(f"Use start_subagent with a task, subagent {' or '.join(TEAM)}, and area {' or '.join(self.areas)}.")
        if self.starts[where] == MOST_STARTS:
            return fail(f"{where} has had {MOST_STARTS} subagents. Go on with what there is.")
        # Step 6: The coordinator decides with the whole question in view. The error has the list of chapters, so
        # Claude picks those that the question needs. Code only limits how often an area can start again.
        area, self.starts[where] = self.areas[where], self.starts[where] + 1
        if self.starts[where] > 1:
            self.log(f"[6] coordinator, again {where}: {task}")
        run_subagent(self.client, who, task, area, self.given_up, self.log, self.wait)

        self.tell_a_person(area)
        # Step 4: Results and errors go up in one piece, with the same fields every time. The status comes from the
        # calls. One failed call doesn't cost the others, and the coordinator sees both.
        result = area.as_result()
        self.log(f"[4] result for {where}: {area.status}" + "".join(f", {e['person']} is with a person" for e in result["errors"] if "person" in e))
        for call, error in area.errors.items():
            if "person" not in error:
                self.log(f"    attempted: {call}, {error['attempts']}x\n"
                         f"    category: {error['category']}, is_retryable: {json.dumps(error['is_retryable'])}\n"
                         f"    partial_results: {', '.join(error['partial_results']) or 'none'}\n    alternatives: {error['alternatives']}")
        return {"content": [{"type": "text", "text": json.dumps(result)}], "isError": area.status == "failed"}

    def tell_a_person(self, area: Area) -> None:
        for call, error in area.errors.items():
            if CATEGORIES[error["category"]].needs_person:
                # Step 5: Some errors nobody in the team can solve, and no waiting helps. Code writes a note for a person
                # at once, and one note for each call. Nobody has to judge here, so this isn't left to Claude.
                if call not in self.notes:
                    self.notes[call] = customers.hand_over({
                        "date": bank.today(), "why": f"{error['category']}: {error['raw_error']}", "call": call,
                        "needed for": area.question, "please": error["alternatives"]})
                    self.log(f"[5] {as_text(self.notes[call])}")
                error["person"] = self.notes[call]

    def write(self) -> list[dict]:
        """Do the research, then write the report. There is a report in every case."""
        areas = "\n".join(f"- {area.name}: {area.question}" for area in self.areas.values())
        run = run_agent(self.client, f"The areas of the question:\n{areas}", system=COORDINATOR, tools=self.tools, call_tool=self.call_tool)
        if not run.finished:
            self.log(f"The coordinator stopped too early: {run.stopped_by}")
        return write_report(self.client, [*self.areas.values()], self.log)


def main() -> None:
    import textwrap

    from claude_env import LIVE, get_client
    from demo.rate_market import QUESTIONS, SCRIPT, set_up
    from errors.old_report import old_report
    from explain import explained

    say = explained({
        1: "Every error gets the same two words. Then only an empty list goes on.",
        2: "Every source says no in its own way. Code reads it at once and names the category.",
        3: "Time helps only a transient error. A wrong input goes back to Claude.",
        4: "Results and errors go up together, always with the same fields.",
        5: "No waiting brings a permission. Code tells a person.",
        6: "The error names the chapters, so the coordinator can choose.",
        7: "Claude writes about what was found, code adds the gaps.",
    })

    def show(words: str, first: str = "  ") -> None:
        print(textwrap.fill(words, 56, initial_indent=first, subsequent_indent="    "))

    print("Question: what do other banks pay, and what do they take?")
    if not LIVE:
        set_up()
        print("\nBEFORE: any error is tried 3 times, then dropped")
        old_report(get_client(SCRIPT), QUESTIONS, say)
        print("Wrong: for three areas the report says that there is\nnothing. But none of these searches ever got an answer.")

    set_up()
    print("\nAFTER: the same question, the same trouble")
    report = MarketReport(get_client(SCRIPT), QUESTIONS, say)
    sections = report.write()
    for section in sections:
        print(f"{section['area'].upper()}: {section['status']}")
        if section["text"]:
            show(section["text"])
        if section["asked"]:
            show("; ".join(section["asked"]), "  rests on: ")
        for gap in section["gaps"]:
            show(gap, "  GAP: ")
    repaired = [error for area in report.areas.values() for error in area.repaired]
    print(f"\nRepaired on the way: {len(repaired)}. Notes for a person: {', '.join(report.notes.values()) or 'none'}")


if __name__ == "__main__":
    main()
