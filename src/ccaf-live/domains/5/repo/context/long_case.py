"""Long cases: the exact facts stay where Claude reads well.

A support conversation that keeps its facts in a block of their own.
  - The block goes with every message, at the end of the request.
  - A new day starts a fresh conversation from facts read again.

Run:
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
from context.tool_budget import fit_tools
from tools.bank_tools import call_tool

SUPPORT = """You answer customers at the support desk of Reedmoor Bank, a small bank. Every message of the customer comes with a \
<case_facts> block, written by the bank's own code: the disputes of this case with exact amounts and days. Only the newest \
block counts. Take everything about disputes from it, word for word. If a dispute was not opened, say so and say why.

For everything else use the tools. Look a payment up before you dispute it. When the customer asks for a dispute, call open_dispute \
also if it looks too late: the bank decides, and its "no" is then on record. Keep the answers short."""


class LongCase:
    """One customer's case, over any number of messages and days."""

    def __init__(self, client, log=quiet):
        self.client = client
        self.log = log
        self.facts = CaseFacts(log)
        self.tools: list[dict] = []  # picked with the first message, then the same
        self.messages: list[dict] = []
        self.last_request = ""  # what Claude was sent with the newest message, as text

    def use_tool(self, name: str, args: dict) -> dict:
        result = call_tool(name, args)
        self.facts.after_tool(name, args, result)
        return trim(name, result)

    def send(self, message: str) -> str:
        """One message of the customer. Returns the answer."""
        message = re.sub("case_facts", "case facts", message, flags=re.IGNORECASE)  # only our code writes a facts block
        # Step 4: Put the transactional facts in a persistent "case facts" block included in each prompt.
        #
        #   Claude reads the end of a long request best, and a long history can bury or blur what was said early. So Elena Marsh's disputes, with their exact amounts and days, go into a <case_facts> block that code writes fresh from CaseFacts, never from the history, and sends with every message she writes, right above her words.
        #
        #   Good practice: send a fresh block of key facts, written by code, with every user message, right above their words, where Claude reads a long request best.
        #   Bad practice: stating the facts once, early, and hoping Claude keeps them: in a long history they get buried, and a later answer can blur amounts or dates.
        #
        #   The older blocks stay where they were, because an earlier part of a conversation must not change: LongCase.send(message) puts self.facts.block() in front of her message and runs it.
        # self.facts.block() writes the facts as text; as the first part of this message it stands at the end of the request, just above her words.
        request = [{"type": "text", "text": self.facts.block()}, {"type": "text", "text": message}]
        # The tools are picked once, with the first message, by fit_tools(client, job, system, messages, log) of Step 8.
        if not self.tools:
            first = [*self.messages, {"role": "user", "content": request}]
            self.tools = fit_tools(self.client, "support", SUPPORT, first, self.log)
        # run_agent(..., history=self.messages) sends the whole earlier conversation, then this message with its block.
        run = run_agent(self.client, request, system=SUPPORT, tools=self.tools, call_tool=self.use_tool, history=self.messages)
        self.last_request = as_text(run.messages[:-1] if run.finished else run.messages)
        # Only a finished run becomes the history; the facts of a run that broke off are kept all the same, in self.facts.
        if run.finished:
            self.messages = run.messages
        return run.answer

    def next_day(self) -> list[str]:
        """Go on with a new conversation. Returns what has changed at the bank meanwhile."""
        # Step 5: Preserve critical information across a new day: drop the long history, keep the facts.
        #
        #   A talk that runs over days grows long, and yesterday's words may no longer be true: overnight Parkside Gym paid back dispute D-503. Starting a fresh conversation is fine, as long as the facts that count come along, and are checked again first.
        #
        #   Good practice: start a new conversation from facts checked again at the source, not from a recap of yesterday's talk, since yesterday's words may no longer be true.
        #   Bad practice: carrying the old history, or a summary of it, into a new day: it keeps growing, and still says D-503 is open after it was paid back.
        #
        #   So code asks the bank for every dispute again, and the new conversation starts from those facts alone, with no recap of yesterday: next_day() returns what has changed.
        # CaseFacts.read_again() calls read_dispute for each dispute and returns what changed; no call to Claude is needed for it.
        changed = self.facts.read_again()
        # The history is emptied, so the next send(message) starts a new conversation that holds only the facts block.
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
        8: "Tool definitions go with every request. Code counts them and sends only this job's tools.",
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
