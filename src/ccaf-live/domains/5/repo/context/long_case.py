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
        self.last_request = ""  # what the model was sent with the newest message, as text

    def use_tool(self, name: str, args: dict) -> dict:
        result = call_tool(name, args)
        self.facts.after_tool(name, args, result)
        return trim(name, result)

    # send(): sends one message of the customer, with the facts block.
    #   def send(...)  makes a function with this name
    #   self           the LongCase object it works on
    #   message: str   input: the customer's words
    #   -> str         returns the answer, as text
    def send(self, message: str) -> str:
        # Only our code writes a facts block, so any "case_facts" that the customer typed becomes "case facts".
        #   re.sub(A, B, message)  a copy of message, every A turned into B
        #   flags=re.IGNORECASE    in any letter case: "CASE_FACTS" too
        message = re.sub("case_facts", "case facts", message, flags=re.IGNORECASE)

        #   Good practice: send a fresh block of key facts, written by code, with every user message, right above their words, where the model reads a long request best.

        #   Bad practice: stating the facts once, early, and hoping the model keeps them: in a long history they get buried, and a later answer can blur amounts or dates.

        # Step 4:

        # The request is two text blocks: first the facts block from self.facts.block(), then the customer's words.
        #   [{...}, {...}]      a list of two dicts, in this order
        #   "type": "text"      says that the block is text
        #   self.facts.block()  the facts as text, written fresh by code
        #   "text": message     the customer's words
        request = [{"type": "text", "text": self.facts.block()}, {"type": "text", "text": message}]

        # The tools are picked once, with the first message (while self.tools is still empty), by fit_tools() of Step 8.
        if not self.tools:
            # The conversation as it will be sent, so that fit_tools() can measure it.
            #   [*self.messages, {...}]  a new list, built from two parts
            #   *self.messages           the earlier messages, one by one
            #   {"role": "user", ...}    this request, as the user's message
            first = [*self.messages, {"role": "user", "content": request}]

            # fit_tools(client, job, system, messages, log) picks the support job's tools for that conversation, and we keep them in self.tools.
            self.tools = fit_tools(self.client, "support", SUPPORT, first, self.log)

        # run_agent() is the loop: it sends the whole earlier conversation, then this message with its block.
        #   self.client              the connection to the model
        #   request                  the facts block and the message
        #   system=SUPPORT           the instructions for the support desk
        #   tools=self.tools         the tools picked above
        #   call_tool=self.use_tool  our function that runs a tool (no ()
        #                            behind it: we pass it on, not call it)
        #   history=self.messages    the whole earlier conversation
        run = run_agent(self.client, request, system=SUPPORT, tools=self.tools, call_tool=self.use_tool, history=self.messages)

        # If the run finished, its last message is the answer, so what the model was sent is every message but that one (run.messages[:-1]).
        if run.finished:
            sent_last = run.messages[:-1]
        else:
            # If the run broke off, it has no answer at the end, so we keep all of its messages (run.messages).
            sent_last = run.messages

        # as_text() writes those messages as one text, and we keep it in self.last_request.
        self.last_request = as_text(sent_last)

        # Only a finished run becomes the history; the facts of a run that broke off are kept all the same, in self.facts.
        if run.finished:
            self.messages = run.messages

        # We return the run's answer text.
        return run.answer

    #   Good practice: start a new conversation from facts checked again at the source, not from a recap of yesterday's talk, since yesterday's words may no longer be true.

    #   Bad practice: carrying the old history, or a summary of it, into a new day: it keeps growing, and still says D-503 is open after it was paid back.

    # next_day(): goes on with a new conversation, from facts read again.
    #   def next_day(self)  a function whose only input is the object
    #   -> list[str]        returns what has changed at the bank meanwhile:
    #                       ["D-503 is now paid back"]
    def next_day(self) -> list[str]:
        # Step 5:

        # self.facts.read_again() asks the bank for every dispute as it is now, and returns the lines of what changed.
        changed = self.facts.read_again()

        # The history is emptied, so the next send(message) starts a new conversation that holds only the facts block.
        self.messages = []

        # We return the list of changes.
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
