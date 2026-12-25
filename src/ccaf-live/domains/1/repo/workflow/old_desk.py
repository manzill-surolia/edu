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
# only_a_prompt(): the same prompt, tools and request as today, no gate.
#   def only_a_prompt(...)  makes a function with this name
#   client                  the connection to the model
#   email: dict             input: one email, with its "from" and its "text"
#   -> str                  returns a text that says what this desk did
def only_a_prompt(client, email: dict) -> str:
    # The record of this email: its claim and its list of concerns.
    #   EmailCase(...)            makes the record that the desk keeps
    #   claims_in(email["text"])  the claim numbers in the text
    #   [0]                       the first of them: "CL-307"
    #   split(client, ...)        the email's concerns, as a list
    case = EmailCase(email, claims_in(email["text"])[0], split(client, email["text"]))

    # We write the request with request_for(case): the email and its concerns.
    request = request_for(case)

    # We fill this email's case into the desk's run_tool with partial(), so the loop can call it with only a tool's name and input.
    #   EmailDesk(client).run_tool  the desk's function that runs a tool
    #   partial(..., case)          the same function, with case filled in
    call_tool = partial(EmailDesk(client).run_tool, case)

    # WRONG: there is no gate. Whatever the model asks for runs, in the order it asks for it.
    #   run_agent(...)         the loop: the model asks for tools
    #   system=SYSTEM          the prompt, with "ALWAYS verify ..."
    #   tools=EmailDesk.tools  the same seven tools as today
    #   call_tool=call_tool    the loop runs it for each call: no Gate
    run = run_agent(client, request, system=SYSTEM, tools=EmailDesk.tools, call_tool=call_tool)

    # True when the email's address belongs to a customer on file.
    #   store.CUSTOMERS.values()     the record of every customer
    #   c["email"] == email["from"]  true when the two addresses match
    #   any(...)                     True when one of them matches
    on_file = any(c["email"] == email["from"] for c in store.CUSTOMERS.values())

    # If the address is on file, the text says "on file".
    if on_file:
        address_status = "on file"
    else:
        # Else it says that the address is not on file.
        address_status = "an address that is not on file"

    # We return what this desk did, as three lines of text.
    #   \"{email['text']}\"   the email's text, in quote marks
    #   {address_status}      'on file', or that the address is not
    #   ', '.join(run.calls)  the calls of the run, ", " between them
    #   \n                    a line break: the next part starts a new line
    return (f"\"{email['text']}\"\n    from {email['from']}, {address_status}\n"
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
