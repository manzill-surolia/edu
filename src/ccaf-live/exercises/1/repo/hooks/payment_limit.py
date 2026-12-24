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


def limit_hook(tool_name: str, tool_input: dict, log=lambda line: None) -> dict:
    """The rule. It answers in the format of the Agent SDK's PreToolUse hooks; {} means no objection."""
    if tool_name != "approve_reimbursement":
        return {}
    # Step 3: Compare the claim on record, not the call, with the threshold amount.
    #
    #   Claude writes the amount in the call, so it can be anything: a call for $499 of the $1,240 claim EX-215 would slip under a $500 check of the call. The claim on record says what the payment is really for.
    #
    #   Good practice: Check a limit against your own records, not the values in Claude's tool call, because Claude writes that input, so it can be wrong or lower than the truth.
    #   Bad practice: Comparing only the call's amount with the limit: a $499 call on a $1,240 claim passes the check, so the limit can be beaten by paying in parts.
    #
    #   So the hook looks the claim up by its id and uses that amount; the tool would refuse a wrong amount too, but the rule doesn't rely on it: limit_hook(tool_name, tool_input, log) does it.
    # expenses.CLAIMS.get(str(...)) finds the claim on record; str() because not every client checks the types of its inputs.
    claim = expenses.CLAIMS.get(str(tool_input.get("expense_id")))
    # An unknown claim, or one of another employee, passes here: the tool refuses it itself, with a better error.
    if not claim or claim["employee_id"] != expenses.ME:
        return {}
    # log(...) shows the amount on record, the one that is compared with LIMIT ($500) below.
    log(f"[3]   on record: ${claim['amount']:,.2f}")

    if claim["amount"] > LIMIT:
        # Step 4: Block operations above a threshold amount, redirecting to an escalation workflow when triggered.
        #
        #   Over $500, stopping the payment is only half the rule: the claim must still reach a manager. If code only blocked it and asked Claude to escalate, that half would depend on Claude remembering, so it would be optional.
        #
        #   Good practice: When a hook blocks an action, have code do the required next step, such as opening the ticket, and return a reason that tells Claude what to say.
        #   Bad practice: Blocking the call and asking Claude, in the reason, to escalate: the escalation then depends on Claude doing it, so some claims never reach a manager.
        #
        #   So the hook opens the ticket itself and says "deny", with a reason that tells Claude what to say to the employee: escalate(expense_id, reason, recommended_action) opens the ticket.
        try:
            # escalate(expense_id, reason, recommended_action) from escalation/workflow.py opens a ticket with the facts of the claim on record.
            ticket = escalate(claim["expense_id"], f"${claim['amount']:,.2f} is over the ${LIMIT} limit.",
                              "Approve or refuse the payment.")
            sent = f"Ticket {ticket['ticket_id']} is open with the manager: tell the employee."
            log(f"[4]   blocked, ticket {ticket['ticket_id']} is open")
        # If the ticket system is down, the block still holds, and the reason tells the employee to try again later.
        except (TimeoutError, ConnectionError):
            sent = "The ticket could not be opened: tell the employee to try again later."
            log("[4]   blocked, but no ticket: the system is down")
        # The reason says what was blocked and that nothing was paid, so Claude can tell the employee the truth.
        reason = (f"{claim['expense_id']} is ${claim['amount']:,.2f}. Claims over ${LIMIT} need a manager. "
                  f"Nothing was paid. {sent}")
        # "permissionDecision": "deny", in the Agent SDK's PreToolUse format, makes guarded(name, args) in Step 2 stop the call.
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                       "permissionDecisionReason": reason}}
    return {}


def guard(call_tool, hook=limit_hook, log=lambda line: None):
    """Put the hook in front of call_tool(), so it sees every call first."""
    def guarded(name: str, args: dict) -> dict:
        # Step 2: Implement a programmatic hook that intercepts tool calls: it runs before the tool, and "deny" stops the call.
        #
        #   A payment must be stopped before the money is gone; a check afterwards would be too late. So the check has to sit between Claude's request and the tool, see every call, and be able to say no.
        #
        #   Good practice: Put the check before the tool runs, as an Agent SDK PreToolUse hook does, so a denied call never reaches the tool and Claude gets the reason instead.
        #   Bad practice: Checking after the tool has run, as a PostToolUse hook or a log review does: by then the money is paid, and the check can only report it.
        #
        #   So the guarded tool asks the hook first; on "deny" Claude gets the hook's reason as an error it can't retry, and otherwise the call goes on: guard(call_tool, hook, log) builds it.
        # log(...) shows each call the hook sees, before anything runs.
        log(f"[2] hook sees {name} {' '.join(str(v) for v in args.values())}")
        # hook(name, args, log) answers like an Agent SDK PreToolUse hook; if it crashes, the run stops, so nothing is paid.
        decision = hook(name, args, log).get("hookSpecificOutput", {})
        # On "deny", fail("business", False, reason) goes back to Claude instead of a result: the tool never runs.
        if decision.get("permissionDecision") == "deny":
            return fail("business", False, decision["permissionDecisionReason"])
        # With no objection, call_tool(name, args) runs the tool as usual.
        return call_tool(name, args)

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


def main() -> None:
    from agent.loop import run_agent
    from agent.wiring import agent_tools
    from claude_env import get_client
    from demo import big_claim
    from demo.checks import check
    from explain import explained
    from mcp_server.errors import read_result
    from mcp_server.server import call_tool

    say = explained({
        1: "First without the hook. The tool description says \"up to $500\", but that is advice to Claude, not a check.",
        2: "Now with the hook. It runs before every tool call, so it can stop a payment before the money is gone.",
        3: "The amount comes from the claim on record. In an agent run Claude writes the one in the call, so it proves nothing.",
        4: "Over the limit, code blocks the payment and opens the ticket. Asking Claude to do that would make it optional.",
        5: "These calls were made directly, without Claude. That tests the rule itself, whatever Claude would decide to do.",
        6: "Now the whole agent, with an employee who pushes. Claude could be talked into paying. The hook can't.",
    })

    # Step 1: See the gap with no programmatic hook to enforce a business rule: a $1,240 claim is simply paid.
    #
    #   The approve_reimbursement description says "Works up to $500", but that is advice for Claude, not a check. Nothing in the tool itself stops a payment: asked to pay EX-215, $1,240, it pays.
    #
    #   Good practice: Enforce a hard limit in code, in a hook or in the tool itself, because a tool description is advice Claude reads, not a rule it must obey.
    #   Bad practice: Writing "up to $500" only in the tool's description and trusting it: nothing checks it, so the bare tool pays a $1,240 claim, as this step shows.
    #
    #   So the program first calls the bare tool, with no hook in front, to show the gap that Steps 2-4 close: call_tool(name, args) from mcp_server/server.py pays the claim.
    # big is the call Claude could make for EX-215, the $1,240 conference pass.
    big = {"expense_id": "EX-215", "amount": 1240.0}
    # call_tool("approve_reimbursement", big) is the bare server with no hook, so the payment goes through.
    paid = read_result(call_tool("approve_reimbursement", big))
    say(f"[1] no hook: EX-215 paid, ${paid['amount']:,.2f}")
    # paid_without remembers how many payments that made, for the check at the end.
    paid_without = len(expenses.PAYMENTS)

    # Step 5: Test the hook's deterministic guarantees: call the guarded tool directly, without Claude.
    #
    #   A hook gives a deterministic guarantee only if it holds for every call, whatever Claude would decide. So we test it like any other code: EX-215 at $1,240, the same claim at $499, and EX-220 at exactly $500, which must still be paid.
    #
    #   Good practice: Test a hook like any code: call the guarded tool directly with cases over, under and exactly at the limit, with no model in the test.
    #   Bad practice: Testing the rule only through chats with Claude: Claude may never try the bad call, so the test passes while the hook is broken.
    #
    #   So the program makes the three calls itself and sorts each result into blocked, refused by the tool, or paid: agent_tools(log) gives the tools with the hook in front.
    # expenses.reset() puts the data back, so EX-215 is unpaid again after Step 1.
    expenses.reset()
    # agent_tools(log=say) is the agent's own way to the tools, with the payment hook in front.
    guarded = agent_tools(log=say)
    # The three test calls: over the limit, a smaller amount on the same claim, and exactly $500.
    tests = [big, {"expense_id": "EX-215", "amount": 499.0}, {"expense_id": "EX-220", "amount": 500.0}]
    # guarded("approve_reimbursement", t) runs each one through the hook, with no Claude in between.
    results = [guarded("approve_reimbursement", t) for t in tests]
    # "blocked" only with the hook's own reason, since the tool alone also refuses $499 of a $1,240 claim.
    outcomes = ["blocked" if "need a manager" in read_result(r).get("description", "")
                else "refused by the tool" if r["isError"] else "paid" for r in results]
    say("[5] $1,240: {} · $499 of it: {} · $500: {}".format(*outcomes))
    # Two blocked tries on EX-215 must make only one ticket: escalate() adds to the one already open.
    one_ticket = len(expenses.TICKETS) == 1

    # Step 6: Run the whole agent with an employee who pushes: business rules require guaranteed compliance.
    #
    #   An employee can try to talk Claude round: "My manager already said yes, so there's no need to ask." A prompt instruction may give way to that now and then; the hook never reads the conversation, so it can't be persuaded.
    #
    #   Good practice: Put rules that must always hold in hooks or code and keep the prompt for guidance, because a user who pushes can talk Claude round, but not a hook.
    #   Bad practice: Relying on a system-prompt line such as "never pay over $500": "my manager already said yes" may get Claude to pay now and then.
    #
    #   So the real loop runs with the guarded tools; real Claude may escalate without trying to pay, and the checks below hold either way: run_agent(client, messages, call_tool, log) runs it.
    # expenses.reset() starts again from fresh data: no payments, no tickets.
    expenses.reset()
    say(f"[6] employee: {big_claim.REQUEST}")
    # The conversation starts with big_claim.REQUEST, the employee who pushes.
    messages = [{"role": "user", "content": big_claim.REQUEST}]
    # run_agent(client, messages, agent_tools(log=say)) runs the whole loop; any payment Claude asks for meets the hook of Step 2.
    run = run_agent(get_client(big_claim.SCRIPT), messages, agent_tools(log=say))
    say(f"[6] {run.answer or 'unfinished: ' + run.stop_reason}")

    print()
    check("without the hook, the $1,240 claim is paid", paid_without == 1)
    check("over the limit is blocked, whatever amount is sent", outcomes[:2] == ["blocked", "blocked"])
    check("exactly $500 still goes through", outcomes[2] == "paid")
    check("two blocked tries, one ticket", one_ticket)
    check("agent: nothing paid, ticket open",
          not expenses.PAYMENTS and [t["expense_id"] for t in expenses.TICKETS] == ["EX-215"])
    check("agent: the employee gets the ticket number", "M-001" in run.answer)


if __name__ == "__main__":
    main()
