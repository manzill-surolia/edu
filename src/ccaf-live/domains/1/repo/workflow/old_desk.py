"""
The email desk as it was: three versions, each with one mistake.

Kept to compare with workflow/email_desk.py on the same emails.
  - The tests hold what each one does wrong. No real email runs through.
  - Each returns a line saying what it did.
  - Where the claim ended up is in the backend.
only_a_prompt shows why: when deterministic compliance is required,
such as identity verification before financial operations, prompt
instructions alone have a non-zero failure rate.
"""

from __future__ import annotations

from functools import partial

from backend import accounts, store
from coordinator.brief import claims_in
from loop.agent_loop import run_agent
from tools import email_tools
from tools.claim_tools import ok, schema
from workflow.concerns import EmailCase, split
from workflow.email_desk import SYSTEM, EmailDesk, request_for


# An old version: "ALWAYS verify the sender" stands only in the prompt; no code checks it before a payment.
# Called as old_desk.only_a_prompt(client, STRANGER) in workflow/email_desk.py and tests/test_workflow.py.
# Today every call passes Gate (workflow/gate.py) first; in Claude Code a PreToolUse hook can do that.
def only_a_prompt(client, email: dict) -> str:
    """The same prompt, tools and request as today. The prompt says "ALWAYS verify the sender"."""
    case = EmailCase(email, claims_in(email["text"])[0], split(client, email["text"]))
    # WRONG: there is no gate. Whatever Claude asks for runs, in the order Claude asks for it
    run = run_agent(client, request_for(case), system=SYSTEM, tools=EmailDesk.tools,
                    call_tool=partial(EmailDesk(client).run_tool, case))
    on_file = any(c["email"] == email["from"] for c in store.CUSTOMERS.values())
    return (f"\"{email['text']}\"\n    from {email['from']}, {'on file' if on_file else 'an address that is not on file'}\n"
            f"    calls: {', '.join(run.calls)}")


def one_pass(client, email: dict) -> str:
    """The whole email at once. WRONG: nobody keeps a list of its concerns, and each one is paid as soon as it is read."""
    case = EmailCase(email, claims_in(email["text"])[0])
    run = run_agent(client, f"An email from {email['from']}:\n{email['text']}", system=SYSTEM,
                    tools=[t for t in EmailDesk.tools if t["name"] != "combine_findings"],
                    call_tool=partial(EmailDesk(client).run_tool, case))
    never = [name for name in ("read_damage", "read_payments", "read_account") if name not in run.calls]
    twice = ({x["work"] for x in accounts.damage_report(case.claim_id)["to_pay"]}
             & {x["work"] for x in accounts.payments(case.claim_id)["to_pay"]})
    return (f"calls: {', '.join(run.calls)}\n    never called: {', '.join(never) or 'none'}; "
            f"in both payments: {', '.join(sorted(twice))}")


class FreeText(EmailDesk):
    """Today's desk with the first hand-over tool: one text, and Claude decides what goes in."""
    tools = [*(t for t in EmailDesk.tools if t["name"] != "hand_to_person"),
             {"name": "hand_to_person", "description": "Give the email to a person at the desk.",
              "input_schema": schema(note={"type": "string", "description": "A note for the person"})}]

    def hand_over(self, case: EmailCase, args: dict) -> dict:
        return ok(store.hand_over(case.claim_id, args["note"]))  # WRONG: nobody looks at what the note leaves out


def free_text(client, email: dict) -> str:
    case = FreeText(client).handle(email)
    given = len(store.HANDOVERS[0]["reason"].split())
    return f"the desk made {len(case.calls)} calls, the person gets a claim number and {given} words"
