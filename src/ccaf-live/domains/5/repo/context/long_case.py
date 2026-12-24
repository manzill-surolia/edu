"""
D5.1 · Long cases: the exact facts stay where Claude reads well
Domain 5 · Context Management & Reliability (15%)

WHAT THE EXAM TESTS
  - Models read the start and the end of a long input best. What
    stands in the middle can be missed, far below the size limit.
  - Tool results pile up: 40 fields come back, 8 are needed. Cut a
    result before it goes into the conversation.
  - Amounts, days and statuses go into a block of case facts, outside
    the history, and the block goes with every prompt.
  - Agents that work for another agent hand over short fields (cause,
    evidence, source, severity), not a report.
  - Long documents: one page per request, plus notes that name the
    page of every finding.

KEY IDEAS
  - It matters where a fact stands, not only that it is there. Code
    copies the few that matter and puts them next to the question.
  - Distractor: "take a model that can hold more text". Wrong: the
    request was not too long. The facts still stand in the middle.
  - Distractor: "condense the history every few messages". Wrong: exact
    amounts and days are the first thing that a recap loses.
  - Distractor: "tell Claude to name exact amounts". Wrong: the order
    doesn't move them out of the middle.

RUN
  python -m context.long_case          scripted replies, no key
  python -m context.long_case --live   real Claude (key in .env)
"""

from __future__ import annotations

import re

from agent.loop import as_text, run_agent
from backend import bank, case_files
from context.case_facts import CaseFacts, quiet, trim
from context.findings import investigate, overview, plan, without_cause
from context.page_notes import clauses_in, read_contract, wrong_pages
from tools.bank_tools import TOOLS, call_tool

SUPPORT = """You answer customers at the support desk of Reedmoor Bank, a small bank. Every message of the customer comes with a \
<case_facts> block, written by the bank's own code: the disputes of this case with exact amounts and days. Only the newest \
block counts. Take everything about disputes from it, word for word. If a dispute was not opened, say so and say why.

For everything else use the tools. Look a payment up before you dispute it. When the customer asks for a dispute, call open_dispute \
also if it looks too late: the bank decides, and its "no" is then on record. Keep the answers short."""


class LongCase:
    """One customer's case, over any number of messages and days."""

    def __init__(self, client, log=quiet):
        self.client = client
        self.facts = CaseFacts(log)
        self.messages: list[dict] = []
        self.last_request = ""  # what Claude was sent with the newest message, as text

    def use_tool(self, name: str, args: dict) -> dict:
        result = call_tool(name, args)
        self.facts.after_tool(name, args, result)
        return trim(name, result)

    def send(self, message: str) -> str:
        """One message of the customer. Returns the answer."""
        message = re.sub("case_facts", "case facts", message, flags=re.IGNORECASE)  # only our code writes a facts block
        # Step 4: Send the block with every message, right above the customer's words, at the end of the request.
        # The older blocks stay where they are, because an earlier part of a conversation must not change.
        request = [{"type": "text", "text": self.facts.block()}, {"type": "text", "text": message}]
        run = run_agent(self.client, request, system=SUPPORT, tools=TOOLS, call_tool=self.use_tool, history=self.messages)
        self.last_request = as_text(run.messages[:-1] if run.finished else run.messages)
        if run.finished:  # a run that broke off is no history to go on from, but its facts are kept
            self.messages = run.messages
        return run.answer

    def next_day(self) -> list[str]:
        """Go on with a new conversation. Returns what has changed at the bank meanwhile."""
        # Step 5: Leave the long history behind and keep the facts. Code asks the bank for each dispute again, so
        # the new conversation starts with a block that is true today, and not with a recap of yesterday.
        changed = self.facts.read_again()
        self.messages = []
        return changed


def main() -> None:
    import textwrap

    from claude_env import LIVE, get_client
    from context import old_case
    from demo.long_day import CLOSE, LAST, MESSAGES, NEXT_MORNING, SCRIPT
    from explain import explained

    say = explained({
        1: "Every field of each look-up stays in the history. The disputes end up in the middle.",
        2: "Cut a result before it is sent the first time. The rest stays in the bank's system.",
        3: "Code copies the exact values from the tool's result, and also why something was refused.",
        4: "The facts go with every message, right above the customer's question.",
        5: "A new conversation needs no old history. Code reads the disputes again first.",
        6: "Short fields instead of a report. Code checks the length and the source.",
        7: "One page per request, plus the notes. Code writes the page number down.",
    })

    def show(answer: str) -> None:
        print("\n".join(textwrap.fill(line, 56, initial_indent="  ", subsequent_indent="    ") for line in answer.splitlines()))

    bank.reset()
    if not LIVE:
        client = get_client(SCRIPT)
        print("BEFORE: three jobs, each with everything in one long request")
        print(f"(scripted Claude skims all but the first and last {CLOSE:,} characters)")
        answer = old_case.old_conversation(client, [*MESSAGES, LAST], say)
        print(f"answer to message {len(MESSAGES) + 1}, which asks for all disputes, their total and the days:")
        show(answer)
        old_plan, reports = old_case.old_plan(client)
        print(f"plan from 5 reports, {reports:,} characters: {len(without_cause(old_plan))} of 5 issues without their cause")
        old_answer, contract = old_case.old_contract(client)
        print(f"contract, all pages in one request of {contract:,} characters:")
        print("\n".join(f"  {mistake}" for mistake in wrong_pages(old_answer)))
        print(f"Wrong: {len(old_case.left_out(answer))} exact values are missing from the answer to Elena Marsh, the plan is\n"
              "general, and clauses are on the wrong page. All of it was in the requests.")
        bank.reset()

    print("\nAFTER, 1: the same conversation")
    case = LongCase(get_client(SCRIPT), say)
    record = call_tool("read_payment", {"payment_id": "T-7301"})
    whole, cut = (len(r["content"][0]["text"]) for r in (record, trim("read_payment", record)))
    say(f"[2] look-up of T-7301: {whole:,} characters before, {cut} now")
    for message in MESSAGES:
        case.send(message)
    answer = case.send(LAST)
    say(f"[4] the last request holds {len(case.last_request):,} characters. Above the question:")
    print(case.facts.block())
    show(answer)
    print(f"  amounts and days that are not in the answer: {', '.join(old_case.left_out(answer)) or 'none'}")

    bank.next_day()
    for dispute_id in [d for d, record in bank.DISPUTES.items() if record["merchant"] == "Parkside Gym"]:
        bank.pay_back(dispute_id)
    say(f"[5] the next day: {', '.join(case.next_day()) or 'nothing has changed'}")
    answer = case.send(NEXT_MORNING)
    say(f"[5] the new conversation starts with {len(case.last_request):,} characters")
    print(NEXT_MORNING)
    show(answer)

    print("\nAFTER, 2: five investigators for complaint K-118")
    client = get_client(SCRIPT)
    found = {issue: investigate(client, issue, say) for issue in case_files.CASE_FILES}
    text = overview(found)
    say(f"[6] all findings together: {len(text):,} characters. The plan:")
    new_plan = plan(client, text)
    show(new_plan)
    print(f"  issues without their cause: {', '.join(without_cause(new_plan)) or 'none'}")

    print("\nAFTER, 3: the loan contract")
    answer, notes = read_contract(client, say)
    say(f"[7] {len(notes.notes)} notes; the longest request had {notes.longest:,} characters")
    show(answer)
    print(f"  {len(clauses_in(answer))} clauses named, on the wrong page: {', '.join(wrong_pages(answer)) or 'none'}")


if __name__ == "__main__":
    main()
