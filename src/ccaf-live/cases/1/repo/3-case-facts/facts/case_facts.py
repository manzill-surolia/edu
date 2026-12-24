"""
The case facts: exact amounts, statuses and actions, copied from results.

after_tool() runs after every tool call and copies what the case needs.
  - It takes a PostToolUse or PostToolUseFailure hook's event,
    in the Claude Agent SDK's own shape.
  - block() is the text that goes with the requests.
  - Claude reads the facts and never writes them,
    so no recap can change a value.
"""

from __future__ import annotations

from dataclasses import dataclass

from mcp_server.tools import read_result

# The structure of a case: which fields of which result are facts,
# and what the block calls them.
# Everything else in a result (the warehouse, the carrier code) stays out.
KEEP = {
    "get_customer": {"email": "email"},
    "lookup_order": {"total": "order total", "status": "status", "due": "due", "tracking_number": "tracking number",
                     "tracking_added_by": "tracking added by"},
    "check_billing": {"charged": "charged to the card", "overcharge": "overcharge", "reason": "reason"},
}
MONEY = {"total", "charged", "overcharge"}
MUST_SAY = {"status", "overcharge"}  # facts the last reply may not leave out
NO_MONEY = "$0.00"  # an overcharge of 0 is an answer: billing was checked and the charge is right


def quiet(line: str) -> None:
    """The default log: say nothing."""


def money(amount: float) -> str:
    return f"${amount:,.2f}"


@dataclass(frozen=True)
class Fact:
    """One exact value. Frozen: nobody rewords it. A new value from a later result makes a new Fact."""
    value: str  # "$47.50", "in transit"
    source: str  # the tool whose result it came from
    was: str = ""  # the values before it, if it changed while the case was open


@dataclass(frozen=True)
class Action:
    """One thing that was done, and who does the work: the agent (automated) or a person (escalated)."""
    ref: str  # "R-001"
    what: str
    by: str
    source: str


class CaseFacts:
    """Everything the conversation must not lose about one customer's case."""

    def __init__(self, log=quiet):
        self.facts: dict[tuple[str, str], Fact] = {}  # (what it is about, its name): ("O-12345", "status")
        self.actions: list[Action] = []
        self.failed: dict[tuple[str, str], str] = {}  # (tool, order): why. Gone once the same call works
        self.log = log

    def after_tool(self, event: dict) -> dict:
        """The hook. {} means it changes nothing about the call: it only reads the result."""
        tool, args = event["tool_name"].split("__")[-1], event["tool_input"]
        call = (tool, args.get("order_id", ""))
        # Step 4: Record a failed call as NOT DONE: if facts incomplete, Claude sees it and can call missing tools to fill gaps.
        #
        #   The first check_billing call gets no answer: the billing system is down. If we simply saved nothing, the facts would show no overcharge, and "we could not check the charge" would look just like "the charge was right". A failed call gives no value, but it is a fact too.
        #
        #   Good practice: Record a failed tool call as a visible NOT DONE line in what Claude reads, so it can make the call again instead of taking silence as a good result.
        #   Bad practice: Saving nothing when a tool fails: Claude sees no problem in the facts and can tell the user all is well, when the check never ran.
        #
        #   So a PostToolUseFailure event saves the error, keyed by tool and order, and the block shows it as a NOT DONE line until the same call works, so Claude knows to make it again: CaseFacts.after_tool(event).
        # A failure saves no value at all, only why the call failed, under (tool, order_id).
        if event["hook_event_name"] == "PostToolUseFailure":
            self.failed[call] = event["error"]
            self.log(f"[4] {tool} FAILED: {event['error']}")
            return {}

        self.failed.pop(call, None)
        data = read_result(event["tool_response"])
        if tool in KEEP:
            self._save(tool, data)
        elif tool in ("process_refund", "escalate_to_human"):
            self._act(tool, data)
        return {}

    def _save(self, tool: str, data: dict) -> None:
        about, new = data.get("order_id") or data["customer_id"], []
        # Step 2: Extract and update case facts from result: copy amounts, dates and statuses out of each tool result.
        #
        #   check_billing's result says, in its own JSON, charged 347.0 and overcharge 47.5: the card took $47.50 too much. That number is exact; Claude's later words about it, or a recap of them, may not be. So the value is copied the moment the result comes back, before anyone rewords it.
        #
        #   Good practice: Copy amounts, dates and statuses out of each tool result in code the moment it returns, so later turns use the exact value, not a rewording of it.
        #   Bad practice: Leaving the numbers only in Claude's replies or a recap: an exact amount can come back rounded or vanish, and nothing exact is left to check against.
        #
        #   So right after each call the hook copies the fields KEEP lists for that tool, with the tool's name beside each value: CaseFacts._save(tool, data).
        # Each field becomes text in one form: money(amount) writes 47.5 as "$47.50", and a missing value is "none".
        for field, name in KEEP[tool].items():
            value = "none" if data[field] is None else money(data[field]) if field in MONEY else str(data[field])
            old = self.facts.get((about, name))
            # A value seen for the first time is saved as a new Fact(value, source).
            if old is None:
                self.facts[about, name] = Fact(value, tool)
                new.append(f"{name} {value}")
            # Step 6: When order status changed during resolution, save the new value and keep the old one as "was".
            #
            #   Between John's first and second message a person at the shipping desk adds a tracking number, so order O-12345 goes from "shipped" to "in transit". The old value isn't wrong, it is history: the customer should hear both how the order is now and how it was.
            #
            #   Good practice: When a value changes mid-case, store the new one as current and the old one marked "was", so Claude gives today's value and can still explain the change.
            #   Bad practice: Overwriting the old value without a trace, or keeping both without saying which is current: Claude may tell the user an out-of-date status.
            #
            #   So when a later result gives the same field a different value, a new Fact holds it, with every earlier value in was: CaseFacts._save(tool, data).
            # Fact is frozen, so the changed value is a new Fact(value, tool, was=...) with the old values joined by commas.
            elif old.value != value:
                self.facts[about, name] = Fact(value, tool, was=", ".join(filter(None, [old.was, old.value])))
                self.log(f"[6] {name}: {old.value} -> {value}")

        if new:
            self.log(f"[2] {tool}: {', '.join(new)}")

    def _act(self, tool: str, data: dict) -> None:
        # Step 5: Keep an audit trail of what actions happened: which actions were automated vs escalated, with references.
        #
        #   John has to know what is already done and what is still open. The refund R-001 of $47.50 is done by the agent itself; the ticket H-001 for the late parcel only passes the work on, and a person still has to do it. "We'll help you" tells him neither.
        #
        #   Good practice: Keep a log, written by code, of each action with its reference and who does it, the agent or a person, so the reply can say what is done and what is still open.
        #   Bad practice: Leaving Claude to remember what it did: its reply can blur a finished refund with a ticket still waiting for a person, and the user can't tell what is open.
        #
        #   So each refund or ticket becomes an Action with its reference, what it was and who does the work: CaseFacts._act(tool, data).
        # A refund is done by the agent itself, so it is "automated".
        if tool == "process_refund":
            done = Action(data["refund_id"], f"refund of {money(data['amount'])} for {data['order_id']}, {data['status']}", "automated", tool)
        else:
            # A ticket from escalate_to_human only passes the work to a team, so it is "escalated".
            done = Action(data["ticket_id"], f"{data['issue'].replace('_', ' ')} of {data['order_id']}, for {data['team']}", "escalated", tool)
        self.actions.append(done)
        self.log(f"[5] {done.by}: {done.ref}, {done.what}")

    def block(self) -> str:
        """The facts as text, one per line, each with the tool it came from. '' while there are none."""
        lines = [f"{about} {name}: {f.value}{f' (was {f.was})' if f.was else ''} [{f.source}]" for (about, name), f in self.facts.items()]
        lines += [f"{a.by}: {a.ref}, {a.what} [{a.source}]" for a in self.actions]
        lines += [f"NOT DONE: {' '.join(call).strip()}: {why}" for call, why in self.failed.items()]
        return "\n".join(["<case_facts>", *lines, "</case_facts>"]) if lines else ""

    def must_say(self) -> list[str]:
        """The values the last reply has to hold: each overcharge, each order's status now, each reference."""
        return [f.value for (_, name), f in self.facts.items() if name in MUST_SAY and f.value != NO_MONEY] + [a.ref for a in self.actions]
