"""
D2.2 · The payout desk: errors that say what to do next
Domain 2 · Tool Design & MCP Integration (18%)

WHAT THE EXAM TESTS
  - MCP marks a failed tool call with isError. An error category,
    isRetryable and a readable text say what kind of failure it was.
  - There are four kinds: transient (a timeout, a service is down),
    validation (bad input), business (a rule says no) and permission.
  - Only a transient error is worth the same call again. The agent
    solves what it can near the failure, and passes on the rest
    together with what it has tried.
  - A search that worked and found nothing is a success with an empty
    list. Only a search that never ran is an error.

KEY IDEAS
  - The tool has to name the failure. Only there is the reason known,
    and every later decision uses it: repeat, explain or pass on.
  - Distractor: "pass on the exception's text, Claude will understand
    it". Weak: the wording changes, it is not for customers, and code
    can't choose a team by it.
  - Distractor: "a person looks at everything that can't be repeated".
    Wrong for a rule: the customer may take what is still possible,
    and then nobody has to decide anything.
  - Distractor: "no answer from the bank, so nothing was paid". Wrong:
    the answer can get lost after the payment. Ask again with the same
    key, so that the bank books it once.

RUN
  python -m errors.payout_desk          scripted replies, no key
  python -m errors.payout_desk --live   real Claude, pretend bank
"""

from __future__ import annotations

import json

from agent.loop import Run, run_agent
from backend import outages, payouts, store
from errors.payout_tools import TOOLS
from errors.recovery import next_moves

JOB = """You answer customers of Larkway Travel Insurance who write about their claims and payouts. The customer is signed \
in, and the tools see only this customer's claims. Answer in two or three short sentences, in plain words. Promise nothing \
that a tool has not confirmed. When a list comes back empty, say that there is nothing."""
SYSTEM = f"{JOB}\n\n{next_moves()}"


def first_message(customer_id: str, says: str) -> str:
    return f"Today is {payouts.TODAY}. {store.CUSTOMERS[customer_id]['name']} ({customer_id}) is signed in and writes:\n{says}"


def answer(client, desk, says: str, *, system: str = SYSTEM, history=()) -> Run:
    """One message of a customer, answered. `desk` holds the tools of this customer for the whole conversation: a Recovery,
    or an OldDesk. history: the messages so far, when the customer writes again after an answer."""
    run = run_agent(client, says if history else first_message(desk.customer_id, says), system=system, tools=TOOLS,
                    call_tool=desk.call_tool, history=history)
    desk.close(run.finished)
    if not run.finished:
        run.answer = "A colleague will write to you."  # a cut-off reply is no answer, and close() has opened a ticket
    return run


def plan_trouble(item: dict) -> None:
    for system, planned in item.get("trouble", {}).items():
        outages.NEXT[system][:] = planned


def main() -> None:
    from claude_env import LIVE, get_client
    from demo.payout_requests import ALL_AT_ONCE, BANK_DOWN, FAILURES, REQUESTS, scripted_claude
    from descriptions.lookups import read_result
    from errors.old_payout import OldDesk, old_call_tool
    from errors.payout_tools import call_tool
    from errors.recovery import Recovery, quiet
    from explain import explained

    say = explained({
        1: "The tool knew the reason and threw it away. The same words come back for every failure.",
        2: "The same failure with fields: a category for the code, a text for the customer.",
        3: "Each failure is named where it happens. Only a transient one is worth a second try.",
        4: "The archive answered: an empty list is a true answer. It didn't answer: that is an error.",
        5: "Nothing is wrong with this call, so code makes it again. The key stops a second payment.",
        6: "A rule says no. The tool also says what is still possible, so the customer can choose.",
        7: "Code picks the team by the category. The ticket brings the facts of the error along.",
    })
    client = get_client([scripted_claude] * 80)  # more replies than the program needs

    def totals() -> str:
        return f"{len(payouts.TICKETS)} with a person, ${sum(p['amount'] for p in payouts.PAYOUTS):,.2f} confirmed by the bank"

    def talk(item: dict, *, log=quiet, step: str = "", tools: tuple = (), aloud: bool = True) -> None:
        """A customer's message, and the second one if there is one, at today's desk. tools: whose calls to show."""
        plan_trouble(item)
        desk, history = Recovery(item["customer"], log=log), []
        for says in filter(None, (item["says"], item.get("then"))):
            if aloud:
                print(f'{store.CUSTOMERS[item["customer"]]["name"]}: "{says}"')
            run = answer(client, desk, says, history=history)
            for call in run.calls:
                if call.name in tools:
                    given = " ".join(str(value) for field, value in call.input.items() if field != "note")
                    outcome = read_result(call.result)["errorCategory"] if call.result["isError"] else "worked"
                    say(f"{step or ' '} {call.name} {given}: {outcome}")
            if aloud:
                print(f"  -> {run.answer}")
            if not run.finished:
                return
            history = run.messages

    print("BEFORE, one error for everything")
    store.reset()
    for item in REQUESTS.values():
        plan_trouble(item)
        run = answer(client, OldDesk(item["customer"]), item["says"], system=JOB)
        errors = dict.fromkeys(read_result(c.result)["error"] for c in run.calls if c.result["isError"])
        say(f'[1] "{item["says"]}"')
        print(f"  {', '.join(errors) or 'no error'} (really: {item['really']})")
    print(f"  4 messages: {totals()}")

    print("\nAFTER, an error with fields")
    store.reset()
    result = call_tool("send_payout", {"claim_id": "TC-118", "amount": 565}, "C-41")
    say(f"[2] send_payout TC-118 565, isError: {json.dumps(result['isError'])}")
    for name, value in read_result(result).items():
        print(f"  {name}: {value if isinstance(value, str) else json.dumps(value)}")
    say(f"[3] {len(FAILURES)} failures: the category, and may the call be repeated?")
    for item in FAILURES:
        store.reset()
        plan_trouble(item)
        error = read_result(call_tool("send_payout", item["args"], item["customer"]))
        print(f"  {item['what']:<33} {error['errorCategory']:<11} {'yes' if error['isRetryable'] else 'no'}")
    for what, trouble in (("no claims in December", []), ("the claims archive is down", ["no answer"])):
        said = []
        for tool in (old_call_tool, call_tool):
            outages.NEXT["claims"][:] = trouble
            result = tool("find_claims", {"since": "2026-12-01"}, "C-41")
            data = read_result(result)
            said.append(data.get("errorCategory", data.get("error")) if result["isError"] else f"no error, {data['claims']}")
        say(f"[4] {what}\n  before: {said[0]}, now: {said[1]}")

    print("\nAFTER, the same four messages")
    store.reset()
    talk(REQUESTS["slow bank"], log=say)
    print(f"  booked by the bank: {len(payouts.BOOKED)} transfer, key {', '.join(payouts.BOOKED)}")
    talk(REQUESTS["over the limit"], step="[6]", tools=("send_payout",))
    talk(REQUESTS["locked"], tools=("find_claims", "escalate_request"))
    talk(REQUESTS["no claims"], tools=("find_claims",))
    print(f"  4 messages: {totals()}")

    print("\nWho takes over: Marek's request, and two new cases")
    tickets = list(payouts.TICKETS)
    store.reset()
    for item in (ALL_AT_ONCE, BANK_DOWN):
        talk(item, aloud=False)
    for ticket in tickets + payouts.TICKETS:
        say(f"[7] {ticket['category']} -> {ticket['team']}")
        print(f"  {store.CUSTOMERS[ticket['customer_id']]['name']}: {ticket['what_happened']}")
    if not LIVE:
        print("\nClaude's part is scripted. Add --live to see what Claude makes of these errors.")


if __name__ == "__main__":
    main()
