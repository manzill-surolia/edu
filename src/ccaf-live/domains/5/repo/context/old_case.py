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


def old_conversation(client, messages: list[str], log=quiet) -> str:
    # Step 1: Show the "lost in the middle" effect: the old desk keeps every look-up whole in the history.
    #
    #   Models reliably process information at the beginning and end of long inputs, but may omit findings from middle sections. Elena Marsh's three disputes are opened in the first half of a talk of twelve messages; every later payment look-up, 40 fields each, lands after them, so her amounts and days drift into the middle of the request, and the answer to her last message can miss them.
    #
    #   Good practice: keep requests short and put the facts that count at the start or end, because Claude can miss details buried in the middle of a long input.
    #   Bad practice: keeping every 40-field look-up whole in the history, as old_case.py does: the disputes drift to the middle, and the last answer can miss them.
    #
    #   There is no fix in this step: it only shows the problem, and Steps 2 to 8 are the fix. old_conversation(client, messages, log) sends every message with the whole history, and nothing in it marks the facts that count.
    # The history starts empty and only grows; nothing in it says which of its facts matter.
    history, answer = [], ""
    for message in messages:
        # run_agent(client, message, system=OLD_SUPPORT, tools=TOOLS, call_tool=call_tool, history=history) puts every tool result in whole: a payment look-up keeps all 40 fields.
        run = run_agent(client, message, system=OLD_SUPPORT, tools=TOOLS, call_tool=call_tool, history=history)
        # A finished run becomes the next message's history, so every look-up is sent again with every later request.
        if run.finished:
            history, answer = run.messages, run.answer

    sent = as_text(history[:-1])  # the last request: everything but its answer
    first, last = (sent.index(d["dispute_id"]) for d in (list(bank.DISPUTES.values())[0], list(bank.DISPUTES.values())[-1]))
    log(f"[1] the last request holds {len(sent):,} characters")
    log(f"[1] the disputes stand at character {first:,} to {last:,} of them")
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
