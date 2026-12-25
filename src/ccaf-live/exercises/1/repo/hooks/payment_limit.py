"""A hook that blocks payments over $500 and escalates them.

It stands in front of every tool call, before the tool runs.
  - The amount is read from the claim on record, not from the call.
  - Over the limit, code blocks the payment and opens the ticket.

Run:
  python -m hooks.payment_limit          scripted replies, no key needed
  python -m hooks.payment_limit --live   real Claude (key in .env)
"""

from __future__ import annotations

from backend import expenses
from escalation.workflow import escalate
from mcp_server.errors import fail

LIMIT = 500  # dollars. Exactly $500 is allowed; one cent more is not.


# limit_hook(): the payment rule. It answers in the format of the Agent SDK's PreToolUse hooks, and {} means no objection.
#   def limit_hook(...)    makes a function with this name; guarded() in
#                          guard() below calls it as hook(name, args, log)
#   tool_name: str         input: the tool the model asked for,
#                          "approve_reimbursement"
#   tool_input: dict       input: the call's input,
#                          {"expense_id": "EX-215", "amount": 499.0}
#   log=lambda line: None  where the log goes; by default nowhere
#   -> dict                returns {} (no objection), or a "deny" with
#                          its reason under "hookSpecificOutput"
def limit_hook(tool_name: str, tool_input: dict, log=lambda line: None) -> dict:
    # Only approve_reimbursement is checked; for any other tool we return {} at once.
    if tool_name != "approve_reimbursement":
        return {}

    #   Good practice: Check a limit against your own records, not the values in the model's tool call, because the model writes that input, so it can be wrong or lower than the truth.

    #   Bad practice: Comparing only the call's amount with the limit: a $499 call on a $1,240 claim passes the check, so the limit can be beaten by paying in parts.

    # Step 3:

    # We read the claim's id from the call's input with get(), which gives None if the model left it out: "EX-215".
    expense_id = tool_input.get("expense_id")

    # We turn the id into text with str(), since our records are keyed by text (None becomes "None", which matches no claim).
    expense_key = str(expense_id)

    # We look the claim up in our own records, expenses.CLAIMS, by that key (get() gives None for an unknown id).
    claim = expenses.CLAIMS.get(expense_key)

    # An unknown claim, or one of another employee, passes here: the tool refuses it itself, with a better error.
    #   not claim                      True when no claim has that id
    #   or                             either side is enough
    #   claim["employee_id"] != ...ME  the claim is not the signed-in
    #                                  employee's ("EMP-12")
    if not claim or claim["employee_id"] != expenses.ME:
        return {}

    # We log the amount on record, the one that is compared with LIMIT ($500) below (`:,.2f` writes it as "1,240.00").
    log(f"[3]   on record: ${claim['amount']:,.2f}")

    # If the amount on record is over LIMIT, code blocks the payment and escalates it.
    if claim["amount"] > LIMIT:
        #   Good practice: When a hook blocks an action, have code do the required next step, such as opening the ticket, and return a reason that tells the model what to say.

        #   Bad practice: Blocking the call and asking the model, in the reason, to escalate: the escalation then depends on the model doing it, so some claims never reach a manager.

        # Step 4:

        # We try to open the ticket; if the ticket system is down (TimeoutError or ConnectionError), the except part runs instead, and the block still holds.
        try:
            # escalate(expense_id, reason, recommended_action) from escalation/workflow.py opens a ticket with the facts of the claim on record, or adds to the one already open for it.
            #   claim["expense_id"]   the claim on record: "EX-215"
            #   f"${...} is over..."  the reason, "$1,240.00 is over the
            #                         $500 limit."
            #   "Approve or ..."      what the manager is asked to do
            ticket = escalate(claim["expense_id"], f"${claim['amount']:,.2f} is over the ${LIMIT} limit.",
                              "Approve or refuse the payment.")

            # We write sent, the line that asks the model to give the employee the ticket number.
            sent = f"Ticket {ticket['ticket_id']} is open with the manager: tell the employee."

            # We log that the payment is blocked and which ticket is open.
            log(f"[4]   blocked, ticket {ticket['ticket_id']} is open")
        except (TimeoutError, ConnectionError):
            # With no ticket, we write sent so that it asks the model to tell the employee to try again later.
            sent = "The ticket could not be opened: tell the employee to try again later."

            # We log that the payment is blocked but no ticket was opened.
            log("[4]   blocked, but no ticket: the system is down")

        # The reason says what was blocked and that nothing was paid, so the model can tell the employee the truth.
        reason = (f"{claim['expense_id']} is ${claim['amount']:,.2f}. Claims over ${LIMIT} need a manager. "
                  f"Nothing was paid. {sent}")

        # We return a "deny" in the Agent SDK's PreToolUse format, which makes guarded(name, args) in Step 2 stop the call.
        #   "hookSpecificOutput"          the part of the answer guarded()
        #                                 reads
        #   "hookEventName": ...          the hook this answer is for
        #   "permissionDecision": "deny"  the call must not run
        #   "permissionDecisionReason"    reason, which goes to the model
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                       "permissionDecisionReason": reason}}

    # At or under the limit there is no objection, so we return {}.
    return {}


# guard(): puts the hook in front of call_tool(), so the hook sees every call first, and returns guarded().
#   def guard(...)         makes a function with this name; agent_tools()
#                          in agent/wiring.py and serve() in
#                          mcp_server/server.py call it
#   call_tool              input: the function that runs one tool, such as
#                          RetryCap(call_tool)
#   hook=limit_hook        input: the check to run first; limit_hook when
#                          it is left out
#   log=lambda line: None  where the log goes; by default nowhere
def guard(call_tool, hook=limit_hook, log=lambda line: None):
    #   Good practice: Put the check before the tool runs, as an Agent SDK PreToolUse hook does, so a denied call never reaches the tool and the model gets the reason instead.

    #   Bad practice: Checking after the tool has run, as a PostToolUse hook or a log review does: by then the money is paid, and the check can only report it.

    # guarded(): runs the hook first, then the tool only if the hook has no objection.
    #   def guarded(...)  makes a function with this name, inside guard();
    #                     the agent's loop calls it for every tool call
    #   name: str         input: the tool's name, "approve_reimbursement"
    #   args: dict        input: the call's input,
    #                     {"expense_id": "EX-215", "amount": 1240.0}
    #   -> dict           returns a result in MCP's format: the tool's, or
    #                     the error made from the hook's reason
    def guarded(name: str, args: dict) -> dict:
        # Step 2:

        # We start an empty list for the call's input values, as text.
        values_as_text = []

        # We go through the input's values (args.values(), without their names), one at a time.
        for value in args.values():
            # We turn each value into text with str() and add it to the list: 1240.0 becomes "1240.0".
            values_as_text.append(str(value))

        # " ".join() puts the texts in one line with a space between them: "EX-215 1240.0".
        given = " ".join(values_as_text)

        # We log the tool's name and its input values, as the hook sees them.
        log(f"[2] hook sees {name} {given}")

        # hook(name, args, log) answers like an Agent SDK PreToolUse hook; if it crashes, the run stops, so nothing is paid.
        answer = hook(name, args, log)

        # We keep its "hookSpecificOutput", or {} when the hook has no objection (get() gives the {} then).
        decision = answer.get("hookSpecificOutput", {})

        # On "deny", fail("business", False, reason) goes back to the model instead of the tool's result: the tool never runs.
        if decision.get("permissionDecision") == "deny":
            return fail("business", False, decision["permissionDecisionReason"])

        # With no objection, call_tool(name, args) runs the tool as usual.
        return call_tool(name, args)

    # We return guarded, which the agent then uses in place of call_tool.
    return guarded


def agent_sdk_options():
    """The same rule for an agent built on the Claude Agent SDK.

    The SDK has hooks built in. This is for comparison:
    the project runs its own loop, so only the tests call it
    (tests/test_payment_limit.py).
    """
    from claude_agent_sdk import ClaudeAgentOptions, HookMatcher

    async def pre_tool_use(input_data, tool_use_id, context):
        return limit_hook(input_data["tool_name"].removeprefix("mcp__expenses__"), input_data["tool_input"])

    # on_failure="block": by default the SDK lets the call through
    # when a hook crashes.
    return ClaudeAgentOptions(hooks={"PreToolUse": [
        HookMatcher(matcher="mcp__expenses__approve_reimbursement", hooks=[pre_tool_use], on_failure="block")]})


# main(): runs this page's Steps 1, 5 and 6 and ends with a PASS or FAIL line for each thing to test.
#   def main()  makes a function with this name; python -m
#               hooks.payment_limit runs it
#   -> None     returns nothing: it prints the run and the checks
def main() -> None:
    # We import run_agent(), the agent's loop from agent/loop.py.
    from agent.loop import run_agent

    # We import agent_tools(), the agent's way to the tools, with the payment hook in front.
    from agent.wiring import agent_tools

    # We import get_client(): scripted replies, or the real client with --live.
    from claude_env import get_client

    # We import demo/big_claim.py: the employee who pushes, and the scripted replies for that run.
    from demo import big_claim

    # We import check(), which prints PASS or FAIL in front of a check's name.
    from demo.checks import check

    # We import explained(), which makes the say() that prints this run's lines.
    from explain import explained

    # We import read_result(), which reads the JSON object inside a tool result.
    from mcp_server.errors import read_result

    # We import call_tool(), the bare server, with no hook in front.
    from mcp_server.server import call_tool

    # explained({...}) gives say(), a print() that puts each step's note above the first line that starts with the step's [number].
    say = explained({
        1: "First without the hook. The tool description says \"up to $500\", but that is advice to Claude, not a check.",
        2: "Now with the hook. It runs before every tool call, so it can stop a payment before the money is gone.",
        3: "The amount comes from the claim on record. In an agent run Claude writes the one in the call, so it proves nothing.",
        4: "Over the limit, code blocks the payment and opens the ticket. Asking Claude to do that would make it optional.",
        5: "These calls were made directly, without Claude. That tests the rule itself, whatever Claude would decide to do.",
        6: "Now the whole agent, with an employee who pushes. Claude could be talked into paying. The hook can't.",
    })

    #   Good practice: Enforce a hard limit in code, in a hook or in the tool itself, because a tool description is advice the model reads, not a rule it must obey.

    #   Bad practice: Writing "up to $500" only in the tool's description and trusting it: nothing checks it, so the bare tool pays a $1,240 claim, as this step shows.

    # Step 1:

    # big is the input of the payment: claim EX-215 and its full amount, $1,240.
    big = {"expense_id": "EX-215", "amount": 1240.0}

    # call_tool("approve_reimbursement", big) is the bare server with no hook, so the payment goes through.
    payment_result = call_tool("approve_reimbursement", big)

    # read_result() reads the JSON object inside that result: the payment, with its amount.
    paid = read_result(payment_result)

    # We print the amount paid, with a thousands comma and two decimals (`:,.2f`).
    say(f"[1] no hook: EX-215 paid, ${paid['amount']:,.2f}")

    # paid_without remembers how many payments that made, for the check at the end.
    paid_without = len(expenses.PAYMENTS)

    #   Good practice: Test a hook like any code: call the guarded tool directly with cases over, under and exactly at the limit, with no model in the test.

    #   Bad practice: Testing the rule only through chats with the model: the model may never try the bad call, so the test passes while the hook is broken.

    # Step 5:

    # expenses.reset() puts the claims back and empties the payments and tickets, so this step starts afresh.
    expenses.reset()

    # agent_tools(log=say) is the agent's own way to the tools, with the payment hook in front.
    guarded = agent_tools(log=say)

    # The three test calls: over the limit, a smaller amount on the same claim, and exactly $500.
    tests = [big, {"expense_id": "EX-215", "amount": 499.0}, {"expense_id": "EX-220", "amount": 500.0}]

    # guarded("approve_reimbursement", t) runs each one through the hook, with no model in between (the brackets are a short for loop).
    results = [guarded("approve_reimbursement", t) for t in tests]

    # We start an empty list for the three outcomes, in the order of the tests.
    outcomes = []

    # We go through the three results one at a time.
    for result in results:
        # read_result(result) reads the JSON object inside the result.
        body = read_result(result)

        # We take its description, or "" when it has none (a payment that went through has none).
        description = body.get("description", "")

        # The outcome is "blocked" only with the hook's own reason, since the tool alone also refuses $499 of a $1,240 claim.
        if "need a manager" in description:
            outcome = "blocked"
        elif result["isError"]:
            # If the result is an error with another reason, the tool itself refused it.
            outcome = "refused by the tool"
        else:
            # If not, the payment went through.
            outcome = "paid"

        # We add the outcome at the end of outcomes.
        outcomes.append(outcome)

    # We print the three outcomes; format(*outcomes) puts them into the {} places (`*` lays the list out item by item).
    #   "... {} ... {} ... {}"  the line, with a place for each outcome
    #   .format(...)            fills the places in their order
    #   *outcomes               the list laid out: "blocked", "blocked",
    #                           "paid"
    say("[5] $1,240: {} · $499 of it: {} · $500: {}".format(*outcomes))

    # Two blocked tries on EX-215 must make only one ticket: escalate() adds to the one already open.
    one_ticket = len(expenses.TICKETS) == 1

    #   Good practice: Put rules that must always hold in hooks or code and keep the prompt for guidance, because a user who pushes can talk the model round, but not a hook.

    #   Bad practice: Relying on a system-prompt line such as "never pay over $500": "my manager already said yes" may get the model to pay now and then.

    # Step 6:

    # We reset the expense system again, for the agent's run.
    expenses.reset()

    # We print the employee's message.
    say(f"[6] employee: {big_claim.REQUEST}")

    # The conversation starts with big_claim.REQUEST, the employee who pushes.
    messages = [{"role": "user", "content": big_claim.REQUEST}]

    # get_client(big_claim.SCRIPT) gives the scripted replies of this run, or the real client with --live.
    client = get_client(big_claim.SCRIPT)

    # agent_tools(log=say) gives the agent's way to the tools, with the payment hook in front.
    agent_call_tool = agent_tools(log=say)

    # run_agent(client, messages, agent_call_tool) runs the whole loop; any payment the model asks for meets the hook of Step 2.
    run = run_agent(client, messages, agent_call_tool)

    # If the agent has an answer, we show it.
    if run.answer:
        shown = run.answer
    else:
        # If not, we show "unfinished:" and the stop_reason.
        shown = "unfinished: " + run.stop_reason

    # We print what we show.
    say(f"[6] {shown}")

    # We print an empty line before the checks.
    print()

    # check() prints PASS or FAIL; here we check that, without the hook, the bare tool made one payment: the $1,240 claim.
    check("without the hook, the $1,240 claim is paid", paid_without == 1)

    # We check that both tries on EX-215, the full amount and $499 of it, were blocked by the hook (outcomes[:2] is the first two).
    check("over the limit is blocked, whatever amount is sent", outcomes[:2] == ["blocked", "blocked"])

    # We check that the $500 claim, exactly at the limit, was still paid.
    check("exactly $500 still goes through", outcomes[2] == "paid")

    # We check that the two blocked tries made only one ticket (one_ticket).
    check("two blocked tries, one ticket", one_ticket)

    # We check that in the agent's run nothing was paid, and the only ticket is for EX-215.
    #   not expenses.PAYMENTS  True when no payment was made
    #   and                    both must be true; the right side
    #                          is only looked at if the left is True
    #   [t["expense_id"] ...]  the claim of each ticket (the
    #                          brackets are a short for loop)
    #   == ["EX-215"]          one ticket, for EX-215
    check("agent: nothing paid, ticket open",
          not expenses.PAYMENTS and [t["expense_id"] for t in expenses.TICKETS] == ["EX-215"])

    # We check that the agent's answer gives the employee the ticket number, M-001.
    check("agent: the employee gets the ticket number", "M-001" in run.answer)


if __name__ == "__main__":
    main()
