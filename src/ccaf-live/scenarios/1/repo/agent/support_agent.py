"""
The complete support agent: every part of this project on one case.

Conversation joins the loop, the guard, the case facts and StuckCheck.
  - evals/score.py runs it on each test ticket.

Run:
  python -m agent.support_agent                  one scripted case
  python -m agent.support_agent --live "message" real Claude, your message
"""

from __future__ import annotations

import sys

from agent.case_facts import CaseFacts, next_request, not_in_facts, shorten
from agent.handoff import as_text, hand_over
from agent.loop import Run, quiet, run_agent
from agent.prompts import SYSTEM
from backend import store
from hooks.refund_guard import RefundGuard
from mcp_server.errors import ok
from mcp_server.server import TOOLS, call_tool, input_problem
from policies.escalation import StuckCheck


class Conversation:
    """One customer's case, over as many messages as it takes."""

    #   Good practice: create new state (the hooks' memory, the facts, the history) for each customer or task, so nothing one case verified or learned can leak into the next.

    #   Bad practice: keeping one guard or facts object for the whole app: the previous customer stays verified, so the next one can reach that customer's orders.

    # __init__(): keeps the client and gives each new Conversation its own guard, case facts, failure count (StuckCheck), recap and list of unknown values.
    #   def __init__(...)  makes the function that sets up a new object; it
    #                      runs when Conversation(client) is called
    #   self               the new Conversation object
    #   client             the connection to the model
    #   log=quiet          where the log goes; quiet writes it nowhere
    def __init__(self, client, log=quiet):
        # Step 1:

        # We keep the connection to the model on the conversation itself, as self.client.
        self.client = client

        # We make a new RefundGuard() for this case only, so no customer verified in an earlier case counts here.
        self.guard = RefundGuard()

        # We make new CaseFacts(log) for this case only, which log their lines with log.
        self.facts = CaseFacts(log)

        # StuckCheck(self.call) counts the failed calls of this case only, in front of Conversation.call(name, args).
        self.tools = StuckCheck(self.call)

        # self.recap holds the earlier talk, one short line per message; it starts empty.
        self.recap: list[str] = []

        # self.unknown holds the ids and amounts of the last answer that no tool result holds.
        self.unknown: list[str] = []

    def call(self, name: str, args: dict) -> dict:
        if name == "escalate_to_human" and not input_problem(name, args):
            return ok(hand_over(self.facts, self.guard, **args))
        return call_tool(name, args)

    def after_tool(self, event: dict) -> dict:
        """Two PostToolUse hooks in one: the guard records who is verified, the facts save and shorten."""
        self.guard.after_tool(event)
        return self.facts.after_tool(event)

    def send(self, message: str) -> Run:
        """One message from the customer. The first goes out as it is, later ones with the facts and the recap."""
        run = run_agent(self.client, next_request(self.facts, self.recap, message), system=SYSTEM, tools=TOOLS,
                        call_tool=self.tools, before_tool=self.guard.before_tool, after_tool=self.after_tool)
        self.recap += [f"customer: {shorten(message)}", f"agent: {shorten(run.answer)}"]
        self.unknown = not_in_facts(run.answer, self.facts)
        return run


def work_ticket(client, message: str) -> Run:
    """A case with a single message, which is what evals/ scores."""
    return Conversation(client).send(message)


def main() -> None:
    from claude_env import LIVE, get_client
    from demo.ticket_replies import SCRIPTS
    from evals.score import load_tickets

    ticket = next(t for t in load_tickets() if t.id == "T05")
    words = " ".join(a for a in sys.argv[1:] if not a.startswith("--"))
    message = words if LIVE and words else ticket.message
    store.reset()
    print(f"customer: {message}")
    chat = Conversation(get_client(SCRIPTS["T05"]))
    run = chat.send(message)
    print(f"tools:    {', '.join(run.calls) or 'none'}\nanswer:   {run.answer}")
    print(f"check:    ids and amounts not in the facts: {', '.join(chat.unknown) or 'none'}")
    for ticket in store.ESCALATIONS:
        print("\nThe colleague gets this note:\n" + as_text(ticket))


if __name__ == "__main__":
    main()
