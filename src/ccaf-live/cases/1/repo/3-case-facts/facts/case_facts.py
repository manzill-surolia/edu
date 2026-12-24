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

    # We define after_tool(): the PostToolUse and PostToolUseFailure hook; it only reads the result and returns a dict (-> dict), where {} changes nothing about the call.
    def after_tool(self, event: dict) -> dict:
        # We take the tool's short name (split("__")[-1] keeps what follows the last "__") and its input, both in one line.
        tool, args = event["tool_name"].split("__")[-1], event["tool_input"]

        # We name the call by its tool and its order_id ("" when it has none), so the same call working later can clear its failure.
        call = (tool, args.get("order_id", ""))

        #   Good practice: Record a failed tool call as a visible NOT DONE line in what the model reads, so it can make the call again instead of taking silence as a good result.

        #   Bad practice: Saving nothing when a tool fails: the model sees no problem in the facts and can tell the user all is well, when the check never ran.

        # Step 4:

        # If the tool failed (a PostToolUseFailure event), we record the failure and save no value.
        if event["hook_event_name"] == "PostToolUseFailure":
            # We keep the error in self.failed under the call, so block() shows it as a NOT DONE line.
            self.failed[call] = event["error"]

            # We log the failed tool and its error.
            self.log(f"[4] {tool} FAILED: {event['error']}")

            # {} means the hook changes nothing about the call.
            return {}

        # The call worked, so we remove an earlier failure of the same call from self.failed (pop with None does nothing when there is none).
        self.failed.pop(call, None)

        # We turn the tool's result (event["tool_response"]) into a dict with read_result().
        data = read_result(event["tool_response"])

        # A tool named in KEEP has values to save, so _save() copies them; process_refund and escalate_to_human did something, so _act() records the action.
        if tool in KEEP:
            self._save(tool, data)
        elif tool in ("process_refund", "escalate_to_human"):
            self._act(tool, data)

        # We return {}: the hook changes nothing about the call.
        return {}

    # We define _save(): it copies the KEEP fields of one tool's result into self.facts as Fact values, and returns nothing (-> None).
    def _save(self, tool: str, data: dict) -> None:
        # The facts are about the result's order_id or, when it has none, its customer_id; new starts as an empty list of the facts seen for the first time.
        about, new = data.get("order_id") or data["customer_id"], []

        #   Good practice: Copy amounts, dates and statuses out of each tool result in code the moment it returns, so later turns use the exact value, not a rewording of it.

        #   Bad practice: Leaving the numbers only in the model's replies or a recap: an exact amount can come back rounded or vanish, and nothing exact is left to check against.

        # Step 2:

        # We go through the fields KEEP lists for this tool, each with the name it gets in the block.
        for field, name in KEEP[tool].items():
            # None becomes "none", a MONEY field becomes dollars with money(), e.g. "$47.50", and anything else becomes text with str() (two if ... else in one line).
            value = "none" if data[field] is None else money(data[field]) if field in MONEY else str(data[field])

            # We look up what was saved before under (about, name) with get(); None if nothing was.
            old = self.facts.get((about, name))

            # A value seen for the first time is saved as a new Fact(value, source).
            if old is None:
                # We save it under (about, name), with the tool as its source.
                self.facts[about, name] = Fact(value, tool)

                # We add "name value" to new, for the log line at the end.
                new.append(f"{name} {value}")

            #   Good practice: When a value changes mid-case, store the new one as current and the old one marked "was", so the model gives today's value and can still explain the change.

            #   Bad practice: Overwriting the old value without a trace, or keeping both without saying which is current: the model may tell the user an out-of-date status.

            # Step 6:

            elif old.value != value:
                # A changed value becomes the new Fact, with the older values in was (filter(None, ...) drops an empty was, and ", ".join puts the rest in a row).
                self.facts[about, name] = Fact(value, tool, was=", ".join(filter(None, [old.was, old.value])))

                # We log the change: the old value -> the new value.
                self.log(f"[6] {name}: {old.value} -> {value}")

        # If any facts were seen for the first time, we log them in one line (", ".join).
        if new:
            self.log(f"[2] {tool}: {', '.join(new)}")

    #   Good practice: Keep a log, written by code, of each action with its reference and who does it, the agent or a person, so the reply can say what is done and what is still open.

    #   Bad practice: Leaving the model to remember what it did: its reply can blur a finished refund with a ticket still waiting for a person, and the user can't tell what is open.

    # We define _act(): it records one action, a refund or a ticket, in self.actions with its reference and who does the work, and returns nothing (-> None).
    def _act(self, tool: str, data: dict) -> None:
        # Step 5:

        # A refund is done by the agent itself, so it is "automated": its Action holds the refund_id, the amount in dollars (money()), the order and the refund's status.
        if tool == "process_refund":
            done = Action(data["refund_id"], f"refund of {money(data['amount'])} for {data['order_id']}, {data['status']}", "automated", tool)
        else:
            # A ticket from escalate_to_human only passes the work to a team, so it is "escalated": its Action holds the ticket_id, the issue (replace turns "_" into spaces), the order and the team.
            done = Action(data["ticket_id"], f"{data['issue'].replace('_', ' ')} of {data['order_id']}, for {data['team']}", "escalated", tool)

        # We append the action to self.actions, which block() lists after the facts.
        self.actions.append(done)

        # We log who does the work, the reference and what was done.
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
