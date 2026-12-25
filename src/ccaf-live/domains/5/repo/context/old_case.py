"""The same three jobs as before, each with everything in one request.

They run with scripted replies only.
  - Nothing here is too long for Claude's context window.
  - The facts are all there, but in the middle of a long text,
    the part a model reads least well.
"""

from __future__ import annotations

from agent.answers import ask
from agent.loop import as_text, run_agent
from backend import bank, case_files, loan_contract
from context.case_facts import money, quiet
from context.findings import plan
from context.page_notes import QUESTION
from tools.bank_tools import TOOLS, call_tool

# An instruction to be exact. It doesn't help:
# it doesn't move the facts out of the middle.
OLD_SUPPORT = """You answer customers at the support desk of Reedmoor Bank, a small bank. Use the tools. Look a payment up before you \
dispute it. Always name the exact amounts and days. Keep the answers short."""

REPORT = """You investigate one issue of a customer's complaint at Reedmoor Bank, a small bank. The message has the log entries of \
this issue. Write a full report about what you have found."""

KEEP_READING = """You read a loan contract of Reedmoor Bank, a small bank, one page at a time. After the last page you get a question. \
Write each clause as "clause 7 (page 2)", with a few words about it."""


#   Good practice: keep requests short and put the facts that count at the start or end, because the model can miss details buried in the middle of a long input.

#   Bad practice: keeping every 40-field look-up whole in the history, as old_case.py does: the disputes drift to the middle, and the last answer can miss them.

# old_conversation(): the old desk, where every look-up stays whole in the history and nothing marks the facts that count.
#   def old_conversation(...)  makes a function with this name
#   client                     input: the connection to the model
#   messages: list[str]        input: the customer's messages, in order
#   log=quiet                  input: where log lines go; quiet drops them
#   -> str                     returns the answer to the last message
def old_conversation(client, messages: list[str], log=quiet) -> str:
    # Step 1:

    # We fill two names at once: the history starts empty, and so does the answer.
    #   history, answer = [], ""  [] goes to history, "" to answer
    history, answer = [], ""

    # We go through the customer's messages, one by one.
    for message in messages:
        # run_agent() puts every tool result in whole: a payment look-up keeps all 40 fields.
        #   client, message      the connection, and the customer's words
        #   system=OLD_SUPPORT   the old instructions: use tools, be exact
        #   tools=TOOLS          the five tools of the support desk
        #   call_tool=call_tool  runs a tool; nothing cuts its result
        #   history=history      everything said so far
        run = run_agent(client, message, system=OLD_SUPPORT, tools=TOOLS, call_tool=call_tool, history=history)

        # A finished run becomes the next message's history, so every look-up is sent again with every later request.
        #   history, answer = A, B  A goes to history, B to answer
        #   run.messages            the whole talk, with this run at the end
        #   run.answer              the model's words to this message
        if run.finished:
            history, answer = run.messages, run.answer

    # The last request as one text: everything but its answer.
    #   history[:-1]  every message but the last one, the answer
    #   as_text(...)  writes the messages as one text
    sent = as_text(history[:-1])

    # Where the first and the last dispute stand in that text.
    #   bank.DISPUTES.values()       the disputes, without their numbers
    #   list(...)[0]                 the first of them
    #   list(...)[-1]                the last of them
    #   for d in (..., ...)          goes through these two
    #   sent.index(d["dispute_id"])  the character where "D-501" starts
    #   first, last = (...)          the two places fill two names
    first, last = (sent.index(d["dispute_id"]) for d in (list(bank.DISPUTES.values())[0], list(bank.DISPUTES.values())[-1]))

    # We log how long the last request is.
    #   len(sent)  how many characters the text has
    #   :,         writes 13787 as 13,787
    log(f"[1] the last request holds {len(sent):,} characters")

    # We log where the disputes stand in it, from the first one to the last.
    #   {first:,}  the place of the first dispute, written as 2,251
    #   {last:,}   the place of the last one, written as 7,660
    log(f"[1] the disputes stand at character {first:,} to {last:,} of them")

    # We return the answer to the last message.
    return answer


def left_out(answer: str) -> list[str]:
    """The amounts and days of the open disputes that an answer doesn't name."""
    values = [v for d in bank.DISPUTES.values() if d["status"] == "open" for v in (money(d["amount"]), d["papers_due"])]
    return [v for v in values if v not in answer]


def old_plan(client) -> tuple[str, int]:
    """Five full reports, one after the other, then the plan. Returns the plan and the length of the reports."""
    reports = "\n\n".join(f"REPORT ABOUT: {issue}\n{ask(client, REPORT, case_files.as_text(issue))}" for issue in case_files.CASE_FILES)
    return plan(client, reports), len(reports)


def old_contract(client) -> tuple[str, int]:
    """One conversation in which every page stays. Returns the answer and the length of the last request."""
    history, answer = [], ""
    for request in [*map(loan_contract.page, loan_contract.PAGES), QUESTION]:
        run = run_agent(client, request, system=KEEP_READING, tools=[], call_tool=None, history=history)
        history, answer = run.messages, run.answer
    return answer, len(as_text(history[:-1]))
