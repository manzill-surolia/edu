"""Errors go up with the results, and the report names its gaps.

A coordinator sends three subagents, one per area of the question.
  - Each area reports its results and errors in one form.
  - What nobody can solve goes to a person at once, in code.

Run:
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

    # call_tool(): runs the coordinator's one tool, start_subagent.
    #   def call_tool(...)  makes a function with this name
    #   self                the MarketReport object it works on
    #   name: str           input: the tool's name, "start_subagent"
    #   args: dict          input: the subagent, the area and the task
    #   -> dict             returns the area's result, as a tool result
    def call_tool(self, name: str, args: dict) -> dict:
        # We read the three inputs, each into a name of its own.
        #   who, where, task = ...  fills three names at once, in this order
        #   args.get(field)         a key's value; None when it is missing
        #   for field in (...)      a short for loop over the three keys
        who, where, task = (args.get(field) for field in ("subagent", "area", "task"))

        # A call that can't be run gets an error that says what a right call looks like.
        #   name != "start_subagent"      another tool was asked for
        #   not isinstance(task, str)     the task is no text
        #   not task.strip()              the task is empty, or only spaces
        #   str(who) not in TEAM          no subagent has this name
        #   str(where) not in self.areas  the question has no such area
        #   A or B or ...                 true when one of the five is true
        #   ' or '.join(TEAM)             the names, " or " between them
        #   fail(...)                     wraps the text as an error
        if name != "start_subagent" or not isinstance(task, str) or not task.strip() or str(who) not in TEAM or str(where) not in self.areas:
            return fail(f"Use start_subagent with a task, subagent {' or '.join(TEAM)}, and area {' or '.join(self.areas)}.")

        # If this area has had MOST_STARTS subagents already, we return fail(), so the coordinator goes on with what there is.
        if self.starts[where] == MOST_STARTS:
            return fail(f"{where} has had {MOST_STARTS} subagents. Go on with what there is.")

        #   Good practice: let the coordinator, which sees the whole question, choose how to recover from an error, and cap its tries in code so it can't loop forever.

        #   Bad practice: having each subagent decide alone to switch source or drop its area: it can't see the whole question, so it may give up on what matters.

        # Step 6:

        # We take the area's record, the Area object for "loans", from self.areas.
        area = self.areas[where]

        # We count one more subagent for the area: its count in self.starts, plus one.
        self.starts[where] = self.starts[where] + 1

        # If this is not the first subagent for the area, we log that the coordinator tries it again, and with what task.
        if self.starts[where] > 1:
            self.log(f"[6] coordinator, again {where}: {task}")

        # run_subagent() gives the coordinator's task to the subagent; its results and errors are written into area.
        #   self.client    the connection to the model
        #   who            the subagent's name: "document-analysis"
        #   task           what to look up: "Read chapters 2, 3, 4 ..."
        #   area           the record that gets the results and the errors
        #   self.given_up  the calls that no subagent makes again
        #   self.log       where the log goes
        #   self.wait      the function that waits before a call is repeated
        run_subagent(self.client, who, task, area, self.given_up, self.log, self.wait)

        # tell_a_person(area) hands each error that needs a person to one, in code (Step 5).
        self.tell_a_person(area)

        #   Good practice: send the coordinator each subagent's findings, status and errors together, so it can tell "nothing found" from "partial" and "failed".

        #   Bad practice: hiding a failure as an empty result, or stopping the whole run when one call fails: either way the coordinator decides on a wrong picture.

        # Step 4:

        # area.as_result() puts the area's status, findings, answered calls, errors and repaired calls in one dict.
        result = area.as_result()

        # The log line starts with the area and its status, area.status: "[4] result for loans: partial".
        status_line = f"[4] result for {where}: {area.status}"

        # We start an empty list for the errors that a person has: one short text for each.
        with_a_person = []

        # We go through the area's errors in the result, in their order.
        for error in result["errors"]:
            # If a person has this error, we add a text with the note's number to with_a_person: ", H-4 is with a person".
            if "person" in error:
                with_a_person.append(f", {error['person']} is with a person")

        # "".join() puts these texts together, with nothing between them.
        notes_text = "".join(with_a_person)

        # We log the area's status, and the note's number for each error that a person has.
        self.log(status_line + notes_text)

        # We go through the area's errors: the log shows what each one gives the coordinator.
        #   area.errors.items()     pairs: a call and its error
        #   for call, error in ...  takes each pair apart into two names
        for call, error in area.errors.items():
            # An error that a person has is left out; for the others we log the fields, one on each line.
            #   "person" not in error  true when no person has this error
            #   {error['attempts']}x   how often it was attempted: "3x"
            #   \n                     a line break: one field on each line
            #   json.dumps(...)        writes False as false, as JSON does
            #   ', '.join(...)         the partial results, as one text
            #   or 'none'              this word when there are none
            if "person" not in error:
                self.log(f"    attempted: {call}, {error['attempts']}x\n"
                         f"    category: {error['category']}, is_retryable: {json.dumps(error['is_retryable'])}\n"
                         f"    partial_results: {', '.join(error['partial_results']) or 'none'}\n    alternatives: {error['alternatives']}")

        # One tool result for the whole area; "isError" is True only when the whole area failed, so one failed call never hides the rest.
        #   json.dumps(result)       writes the area's result as JSON text
        #   {"type": "text", ...}    the block that carries the text
        #   area.status == "failed"  True or False: did the whole area fail?
        return {"content": [{"type": "text", "text": json.dumps(result)}], "isError": area.status == "failed"}

    # tell_a_person(): gives each error that needs a person to one, at once.
    #   def tell_a_person(...)  makes a function with this name
    #   self                    the MarketReport object it works on
    #   area: Area              input: the area whose errors are looked at
    #   -> None                 returns nothing: it writes into the errors
    def tell_a_person(self, area: Area) -> None:
        # We go through each call of the area that ended in an error.
        #   area.errors.items()     pairs: a call and its error
        #   for call, error in ...  takes each pair apart into two names
        for call, error in area.errors.items():
            # CATEGORIES says for the error's category whether only a person can solve it.
            #   error["category"]  the error's category: "permission"
            #   CATEGORIES[...]    finds what this category means
            #   .needs_person      True when nobody in the team can solve it
            if CATEGORIES[error["category"]].needs_person:
                #   Good practice: send errors no retry can fix (no right to read, a reply nobody understands) to a person in code at once, instead of letting the model retry or guess.

                #   Bad practice: letting the agent keep retrying or working around an access error: it can't succeed, and the model may fill the gap with a guess.

                # Step 5:

                # If no person has a note for this call yet, we write one.
                if call not in self.notes:
                    # hand_over() gives the note to a person and returns the note's number, "H-4".
                    #   self.notes[call] = ...  keeps the note's number
                    #   "date": bank.today()    today's date: "2026-04-23"
                    #   "why": f"..."           the category and raw error
                    #   "call": call            the call that got no answer
                    #   "needed for": ...       the area's question
                    #   "please": ...           what the person can do
                    self.notes[call] = customers.hand_over({
                        "date": bank.today(), "why": f"{error['category']}: {error['raw_error']}", "call": call,
                        "needed for": area.question, "please": error["alternatives"]})

                    # We log the note, written out as text by as_text().
                    self.log(f"[5] {as_text(self.notes[call])}")

                # The error now says who has it (the note's number), so the coordinator and the report know.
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
