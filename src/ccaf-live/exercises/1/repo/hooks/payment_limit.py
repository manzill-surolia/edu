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

    #   Good practice: Check a limit against your own records, not the values in Claude's tool call, because Claude writes that input, so it can be wrong or lower than the truth.

    #   Bad practice: Comparing only the call's amount with the limit: a $499 call on a $1,240 claim passes the check, so the limit can be beaten by paying in parts.

    # Step 3:

    claim = expenses.CLAIMS.get(str(tool_input.get("expense_id")))
    # An unknown claim, or one of another employee, passes here: the tool refuses it itself, with a better error.
    if not claim or claim["employee_id"] != expenses.ME:
        return {}
    # log(...) shows the amount on record, the one that is compared with LIMIT ($500) below.
    log(f"[3]   on record: ${claim['amount']:,.2f}")

    if claim["amount"] > LIMIT:
        #   Good practice: When a hook blocks an action, have code do the required next step, such as opening the ticket, and return a reason that tells Claude what to say.

        #   Bad practice: Blocking the call and asking Claude, in the reason, to escalate: the escalation then depends on Claude doing it, so some claims never reach a manager.

        # Step 4:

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

    #   Good practice: Put the check before the tool runs, as an Agent SDK PreToolUse hook does, so a denied call never reaches the tool and Claude gets the reason instead.

    #   Bad practice: Checking after the tool has run, as a PostToolUse hook or a log review does: by then the money is paid, and the check can only report it.

    def guarded(name: str, args: dict) -> dict:
        # Step 2:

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

    #   Good practice: Enforce a hard limit in code, in a hook or in the tool itself, because a tool description is advice Claude reads, not a rule it must obey.

    #   Bad practice: Writing "up to $500" only in the tool's description and trusting it: nothing checks it, so the bare tool pays a $1,240 claim, as this step shows.

    # Step 1:

    big = {"expense_id": "EX-215", "amount": 1240.0}
    # call_tool("approve_reimbursement", big) is the bare server with no hook, so the payment goes through.
    paid = read_result(call_tool("approve_reimbursement", big))
    say(f"[1] no hook: EX-215 paid, ${paid['amount']:,.2f}")
    # paid_without remembers how many payments that made, for the check at the end.
    paid_without = len(expenses.PAYMENTS)

    #   Good practice: Test a hook like any code: call the guarded tool directly with cases over, under and exactly at the limit, with no model in the test.

    #   Bad practice: Testing the rule only through chats with Claude: Claude may never try the bad call, so the test passes while the hook is broken.

    # Step 5:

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

    #   Good practice: Put rules that must always hold in hooks or code and keep the prompt for guidance, because a user who pushes can talk Claude round, but not a hook.

    #   Bad practice: Relying on a system-prompt line such as "never pay over $500": "my manager already said yes" may get Claude to pay now and then.

    # Step 6:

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
