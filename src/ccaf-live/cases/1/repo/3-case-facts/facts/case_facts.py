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
        # Step 4: Write down a failed call instead of a value.
        #   Why: "could not check billing" must not look like "no overcharge".
        #   - A failed call gives no value, so no value is saved.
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
        # Step 2: Copy the exact values out of the tool's result.
        #   Why: Claude's words and a recap can change a value; a result can't.
        #   - Right after the call, with the tool's name beside each value.
        for field, name in KEEP[tool].items():
            value = "none" if data[field] is None else money(data[field]) if field in MONEY else str(data[field])
            old = self.facts.get((about, name))
            if old is None:
                self.facts[about, name] = Fact(value, tool)
                new.append(f"{name} {value}")
            # Step 6: Replace a value that changed, and keep the old one as "was".
            #   Why: a person may have worked on the order meanwhile.
            #   - The facts then say both how it is now and how it was.
            elif old.value != value:
                self.facts[about, name] = Fact(value, tool, was=", ".join(filter(None, [old.was, old.value])))
                self.log(f"[6] {name}: {old.value} -> {value}")

        if new:
            self.log(f"[2] {tool}: {', '.join(new)}")

    def _act(self, tool: str, data: dict) -> None:
        # Step 5: Write down each action with its reference and who does it.
        #   Why: the customer must know what is done and what is still open.
        #   - A refund is done by the agent (automated).
        #   - A ticket only passes the work on: a person still has to do it.
        if tool == "process_refund":
            done = Action(data["refund_id"], f"refund of {money(data['amount'])} for {data['order_id']}, {data['status']}", "automated", tool)
        else:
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
