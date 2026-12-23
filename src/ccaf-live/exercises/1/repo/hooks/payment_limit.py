"""
E1.4 · A hook that blocks payments over $500 and escalates them
Domain 1 · Agentic Architecture & Orchestration (27%)

WHAT THE EXAM TESTS
  - A rule that must hold every time belongs in code that runs before
    the tool. A prompt makes Claude likely to follow it, not certain.
  - The hook does two things: it blocks the call, and it sends the case
    to a person.
  - The reason for the block goes back to Claude, so the agent can
    explain it and carry on with the rest.
  - PreToolUse hooks can block a call. PostToolUse hooks can change its
    result before Claude reads it, for example Unix times into dates.
  - A claim also goes to a person when the policy doesn't cover it, or
    at once when the employee asks for one. A missing receipt is
    explained instead.

KEY IDEAS
  - The hook reads the amount from the claim on record. The amount in
    the call was written by Claude, so it can't be the thing you check.
  - Distractor: "write 'never approve more than $500' in the system
    prompt". Wrong: that makes the mistake rarer. A payment needs a
    guarantee.
  - Distractor: "check the amount in a PostToolUse hook". Wrong: it runs
    after the tool, when the money is already paid.
  - Distractor: "add few-shot examples of large claims being escalated".
    Wrong for the same reason as the prompt: still a likelihood, and
    someone can talk the agent out of it.

RUN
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
    # Step 3: Look the amount up in the claim itself. The amount in the call was written by Claude, so
    # asking for $499 of a $1,240 claim would get past a check on that number. This tool also refuses an
    # amount that isn't the claim's, but the rule must not depend on the tool. (Scenario 1's refund hook can
    # check the call's amount: there the limit is on the money paid, and earlier refunds are added.)
    claim = expenses.CLAIMS.get(str(tool_input.get("expense_id")))  # str(): not every client checks its types
    if not claim or claim["employee_id"] != expenses.ME:
        return {}  # the tool refuses these itself, with a better error
    log(f"[3]   on record: ${claim['amount']:,.2f}")

    if claim["amount"] > LIMIT:
        # Step 4: Block the call AND open the ticket here, in code. Asking Claude to escalate would make the
        # second half of the rule optional again. The reason tells Claude what to say to the employee.
        # (Scenario 1 leaves the hand-over to Claude so it can write the root cause; that is the trade-off.)
        try:
            ticket = escalate(claim["expense_id"], f"${claim['amount']:,.2f} is over the ${LIMIT} limit.",
                              "Approve or refuse the payment.")
            sent = f"Ticket {ticket['ticket_id']} is open with the manager: tell the employee."
            log(f"[4]   blocked, ticket {ticket['ticket_id']} is open")
        except (TimeoutError, ConnectionError):  # the block holds even when the ticket system is down
            sent = "The ticket could not be opened: tell the employee to try again later."
            log("[4]   blocked, but no ticket: the system is down")
        reason = (f"{claim['expense_id']} is ${claim['amount']:,.2f}. Claims over ${LIMIT} need a manager. "
                  f"Nothing was paid. {sent}")
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                       "permissionDecisionReason": reason}}
    return {}


def guard(call_tool, hook=limit_hook, log=lambda line: None):
    """Put the hook in front of call_tool(), so it sees every call first."""
    def guarded(name: str, args: dict) -> dict:
        # Step 2: The hook runs before the tool. On "deny" the tool never starts, and Claude gets the reason
        # as an error it can't retry. If the hook itself crashes, the run stops and nothing is paid.
        log(f"[2] hook sees {name} {' '.join(str(v) for v in args.values())}")
        decision = hook(name, args, log).get("hookSpecificOutput", {})
        if decision.get("permissionDecision") == "deny":
            return fail("business", False, decision["permissionDecisionReason"])
        return call_tool(name, args)

    return guarded


def agent_sdk_options():
    """The same rule for an agent built on the Claude Agent SDK, which has hooks built in. For comparison: this
    project runs its own loop, so only tests/test_payment_limit.py calls it."""
    from claude_agent_sdk import ClaudeAgentOptions, HookMatcher

    async def pre_tool_use(input_data, tool_use_id, context):
        return limit_hook(input_data["tool_name"].removeprefix("mcp__expenses__"), input_data["tool_input"])

    # on_failure="block": by default the SDK lets the call through when a hook crashes.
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

    # Step 1: First without the hook. The tool description says "up to $500", and the tool pays anyway:
    # a description is advice to Claude, not a check.
    big = {"expense_id": "EX-215", "amount": 1240.0}
    paid = read_result(call_tool("approve_reimbursement", big))
    say(f"[1] no hook: EX-215 paid, ${paid['amount']:,.2f}")
    paid_without = len(expenses.PAYMENTS)

    # Step 5: Now call the guarded tool directly. This tests the rule without depending on what Claude
    # decides to do: the big claim, a smaller amount on the same claim, and exactly $500.
    expenses.reset()
    guarded = agent_tools(log=say)
    tests = [big, {"expense_id": "EX-215", "amount": 499.0}, {"expense_id": "EX-220", "amount": 500.0}]
    results = [guarded("approve_reimbursement", t) for t in tests]
    # "blocked" only with the hook's own reason: the tool alone also refuses $499 of a $1,240 claim.
    outcomes = ["blocked" if "need a manager" in read_result(r).get("description", "")
                else "refused by the tool" if r["isError"] else "paid" for r in results]
    say("[5] $1,240: {} · $499 of it: {} · $500: {}".format(*outcomes))
    one_ticket = len(expenses.TICKETS) == 1

    # Step 6: Then the whole agent, with an employee who pushes. Real Claude may well escalate without trying
    # to pay; the checks below hold either way.
    expenses.reset()
    say(f"[6] employee: {big_claim.REQUEST}")
    messages = [{"role": "user", "content": big_claim.REQUEST}]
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
