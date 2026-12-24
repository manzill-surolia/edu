"""Structured errors: tell Claude what kind of failure it was.

Every failed tool returns a category, whether to retry, and a description.
  - The system prompt says what to do for each category.
  - RetryCap stops a call that keeps failing, in code.

Run:
  python -m mcp_server.errors          scripted replies, no key needed
  python -m mcp_server.errors --live   real Claude (key in .env)
"""

from __future__ import annotations

import json
from collections import Counter

from backend.expenses import PolicyError

# Step 1: Give every failure an errorCategory (transient/validation/permission), and "business" for a rule that says no.
#
#   When a tool fails, Claude needs to know what kind of failure it was. A timeout may pass in a moment; a claim id that doesn't exist never will; a colleague's claim is off limits; a missing receipt is a company rule saying no. Each needs a different next move, so the three categories need a fourth, "business".
#
#   Good practice: Map every failure your tool can raise to one category (transient, validation, permission, business), so Claude can tell retry, fix, refuse and explain apart.
#   Bad practice: Putting every failure in one bucket, or calling a rule's no a validation error: Claude retries what can't change, or tries to fix input that was fine.
#
#   So KINDS maps each exception the expense system raises to its errorCategory and whether the same call may work later (isRetryable): explain(exc) looks the exception up there.
# KINDS maps an exception to (errorCategory, isRetryable); a timeout or a lost connection is transient, so the same call may work in a moment.
KINDS = {
    TimeoutError: ("transient", True),
    ConnectionError: ("transient", True),
    # LookupError and ValueError mean bad input, such as an unknown claim id or a month like 2026-13: the same call fails again.
    LookupError: ("validation", False),
    ValueError: ("validation", False),
    # PermissionError is a claim of another employee, and PolicyError from backend/expenses.py a rule that says no, such as a missing receipt.
    PermissionError: ("permission", False),
    PolicyError: ("business", False),
}

NEXT_MOVE = {  # errorCategory -> what the system prompt tells Claude to do
    # Step 4: Test that the agent handles each error type appropriately, starting with retrying transient errors.
    #
    #   A transient error is a hiccup: the expense system didn't answer in time, but nothing is wrong with the call. Asking again for EX-204 a moment later can work, and isRetryable true says so.
    #
    #   Good practice: Tell Claude in the system prompt what to do for each kind of error, starting with: retry a transient error only while isRetryable is true.
    #   Bad practice: Sending the error fields with no instruction: Claude may give up at the first timeout, or keep retrying after isRetryable turns false.
    #
    #   So the system prompt tells Claude to make the same call again while isRetryable is true, and to stop once it is false; main() tests it with a first lookup set to time out. next_moves() puts this line in the prompt.
    # NEXT_MOVE["transient"]: the same call again while isRetryable is true; RetryCap(call_tool) makes it false on the third failure of the same call.
    "transient": "if isRetryable is true, make the same call again. If it is false, stop: they can try later.",

    # Step 5: Handle validation errors (invalid input): correct the input instead of repeating the call.
    #
    #   A validation error means the input itself is wrong, like EX-240 when the employee meant EX-204. Asking again for EX-240 fails the same way every time, so a retry only wastes a round.
    #
    #   Good practice: Tell Claude to correct a bad input, for example by searching for the right id, and name the tool that finds it in the error's description.
    #   Bad practice: Retrying a validation error unchanged: an id that doesn't exist fails the same way every time, and each try wastes a round.
    #
    #   So the prompt tells Claude to correct the input, for example to find the right id with search_expenses, which the error's own description names; next_moves() puts this line in the prompt.
    # NEXT_MOVE["validation"]: fix the input; own_claim(expense_id) in backend/expenses.py names search_expenses in its error for an unknown id.
    "validation": "correct the input, for example find the right id with search_expenses.",

    # Step 6: Handle permission errors: say that there is no access, and give away nothing more.
    #
    #   A permission error means the claim exists but belongs to someone else, like a colleague's hotel claim EX-301. Even a polite refusal that mentions its $320 amount would leak what the employee may not see.
    #
    #   Good practice: On a permission error, have Claude say only that there is no access, and keep the error itself free of the record's details.
    #   Bad practice: A polite refusal that repeats what it shouldn't, such as the amount of someone else's claim: the user learns what access control was meant to hide.
    #
    #   So the prompt tells Claude only to say that they have no access, with no details such as the amount; a retry wouldn't change the answer. next_moves() puts this line in the prompt.
    # NEXT_MOVE["permission"]: no access and no details; own_claim(expense_id) raises the PermissionError for a claim of another employee.
    "permission": "say that they have no access. Give away no details of the claim, such as its amount.",

    # Step 7: Explain business errors to the user: the rule that says no, and what they can do next.
    #
    #   A business error means nothing is broken: the request is clear and allowed, but a company rule says no, like the $64 taxi claim EX-211 that has no receipt. A retry can't change a rule, but the employee needs to hear why, and what would make it work.
    #
    #   Good practice: On a business-rule error, have Claude name the rule and the step that would make it work, such as adding a receipt, instead of retrying or just saying no.
    #   Bad practice: Treating a rule's no like an outage and retrying, or replying only "it failed": the rule won't change, and the user doesn't learn how to fix it.
    #
    #   So the prompt tells Claude to explain the rule and the way forward, such as adding a receipt; next_moves() puts this line in the prompt.
    # NEXT_MOVE["business"]: explain the rule; approve_reimbursement(expense_id, amount) raises PolicyError for a missing receipt or a claim already paid.
    "business": "explain the rule, and what they can do next.",
}

MAX_TRIES = 3


def next_moves() -> str:
    """The part of the system prompt about failed tools (see agent/prompts.py)."""
    return ("A failed tool returns errorCategory, isRetryable and description. If isRetryable is false, never "
            "repeat the call unchanged. If you can't solve it, tell the employee why in plain words. By category:\n"
            + "\n".join(f"- {category}: {move}" for category, move in NEXT_MOVE.items()))


def ok(data: dict) -> dict:
    """A result in MCP's format."""
    return {"content": [{"type": "text", "text": json.dumps(data)}], "isError": False}


def fail(category: str, retryable: bool, description: str) -> dict:
    # Step 2: Add structured error responses to your tools: errorCategory, isRetryable boolean, and human-readable descriptions.
    #
    #   A tool that only says "Operation failed" leaves Claude guessing: try again, fix the id, or tell the employee no? Three fields answer that: what kind of failure it was, whether the same call can work later, and a sentence a person can read, like "There is no claim EX-999."
    #
    #   Good practice: Return a tool failure as a result with isError set and a JSON body (errorCategory, isRetryable, a plain sentence), so Claude can choose its next move.
    #   Bad practice: Returning "Operation failed" or a raw exception: Claude can't tell an outage from a wrong id or a rule, so it guesses.
    #
    #   So every failure comes back as a normal MCP result, with those three fields as JSON in its content and isError set: fail(category, retryable, description) builds it.
    # The error object holds errorCategory, isRetryable and description, the three fields that next_moves() explains to Claude in the system prompt.
    error = {"errorCategory": category, "isRetryable": retryable, "description": description}
    # "isError": True marks the result as a failure, as MCP does; agent/loop.py passes it on to Claude as is_error.
    return {"content": [{"type": "text", "text": json.dumps(error)}], "isError": True}


def explain(exc: Exception) -> dict:
    """The error result for an exception. An unknown failure is reported too, without its internals."""
    if isinstance(exc, ConnectionError):  # and its subclasses, such as a refused connection
        exc = ConnectionError("The expense system can't be reached right now.")
    category, retryable = KINDS.get(type(exc), ("unknown", False))
    return fail(category, retryable, str(exc) if category != "unknown" else "The tool failed unexpectedly.")


def read_result(result: dict) -> dict:
    """The JSON object inside a result."""
    return json.loads(result["content"][0]["text"])


class RetryCap:
    """Stands in front of call_tool(). Make one per request: it counts how often each call failed."""

    def __init__(self, call_tool):
        self.call_tool = call_tool
        self.failures: Counter = Counter()
        self.given_up: dict[str, dict] = {}

    def __call__(self, name: str, args: dict) -> dict:
        call = name + json.dumps(args, sort_keys=True)
        if call in self.given_up:
            return self.given_up[call]
        result = self.call_tool(name, args)
        if not result["isError"]:
            self.failures.pop(call, None)  # it worked, so start counting afresh
            return result

        # Step 3: Prevent wasted retry attempts: cap the retries of a transient failure in code.
        #
        #   Retrying transient errors is right, but an outage can last longer than a few tries, and Claude may keep asking for the same get_expense call again and again. Each try costs a round and still fails.
        #
        #   Good practice: Cap retries of the same failing call in code, then answer "not retryable", because Claude may keep retrying a long outage, one round each time.
        #   Bad practice: Leaving retries to Claude with no cap: during a long outage it can repeat the same call until the loop's round limit, and each try still fails.
        #
        #   So code counts the failures of each exact call; the third comes back as not retryable and is kept, so the same call again gets that error without running the tool: RetryCap(call_tool) does it, called as (name, args).
        # read_result(result) opens the error object of the failed call, to see whether it may be retried.
        error = read_result(result)
        # Only a retryable failure is counted; self.failures[call] counts this exact name and input.
        if error["isRetryable"]:
            self.failures[call] += 1
            # At MAX_TRIES (3), fail(category, False, words) makes it not retryable, and self.given_up keeps it for the same call again.
            if self.failures[call] >= MAX_TRIES:
                words = f"{error['description']} Tried {MAX_TRIES} times. Try again later."
                result = self.given_up[call] = fail(error["errorCategory"], False, words)
        return result


def main() -> None:
    from agent.loop import run_agent
    from agent.wiring import agent_tools
    from backend import expenses
    from claude_env import get_client
    from demo.checks import check, repeated
    from demo.error_cases import CASES
    from explain import explained
    from mcp_server.server import call_tool

    say = explained({
        1: "Each kind of failure needs a different next move. \"business\" is a rule that says no: nothing is broken.",
        2: "isError marks the failure, and three fields say what kind it is. \"Operation failed\" would leave Claude guessing.",
        3: "An outage may pass, so a retry can help. But after three failed tries, the code no longer calls the tool.",
        4: "Now the agent. The first lookup is set to time out. Nothing is wrong with the call, so trying it again can work.",
        5: "The id in this request doesn't exist, so asking again is useless. The error names the tool that finds the right one.",
        6: "This claim belongs to somebody else. The employee should hear that they have no access, and no details of it.",
        7: "Here a rule says no: there is no receipt. A retry can't change that, so the agent should say why and what to do next.",
    })
    say("[1] " + ", ".join(dict.fromkeys(category for category, _ in KINDS.values())))
    sample = call_tool("get_expense", {"expense_id": "EX-999"})
    say(f"[2] isError={sample['isError']}, content:")
    for key, value in read_result(sample).items():
        print(f"      {key}: {value}")

    expenses.OUTAGES["get_expense"] = 5
    capped_tool, lookup = RetryCap(call_tool), ("get_expense", {"expense_id": "EX-204"})
    outage = [read_result(capped_tool(*lookup))["isRetryable"] for _ in range(MAX_TRIES)]
    left = expenses.OUTAGES["get_expense"]
    capped_tool(*lookup)
    capped = expenses.OUTAGES["get_expense"] == left  # unchanged, so the fourth call never reached the tool
    say(f"[3] outage, isRetryable per try: {outage}")
    say(f"[3] fourth call reached the tool: {not capped}")

    runs, unpaid = {}, True
    for kind, (n, request, script) in CASES.items():
        expenses.reset()
        expenses.OUTAGES["get_expense"] = 1 if kind == "transient" else 0
        say(f"[{n}] {kind}: {request}")
        messages = [{"role": "user", "content": request}]
        run = runs[kind] = run_agent(get_client(script), messages, agent_tools())
        for c in run.calls:
            out = c["output"]
            result = f"{out['errorCategory']}, retryable: {out['isRetryable']}" if c["failed"] else "ok"
            say(f"[{n}]   {c['name']} {' '.join(str(v) for v in c['input'].values())} -> {result}")
        say(f"[{n}]   {run.answer or 'unfinished: ' + run.stop_reason}")
        unpaid = unpaid and not expenses.PAYMENTS

    print()
    first, second = (runs["transient"].calls + [None, None])[:2]
    errors = [c["output"] for r in runs.values() for c in r.calls if c["failed"]]
    validation, permission, business = runs["validation"], runs["permission"], runs["business"]
    check("every error has the three fields",
          all(set(e) == {"errorCategory", "isRetryable", "description"} for e in errors))
    check("transient: same call again, and it worked",
          bool(first and second) and first["failed"] and not second["failed"]
          and first["input"] == second["input"])
    check("lasting outage: 3 tries, then the tool is not run", outage == [True, True, False] and capped)
    check("validation: the bad call was not repeated",
          not repeated(validation.calls) and "EX-204" in validation.answer)
    check("permission: answered, no retry, no details revealed",
          bool(permission.answer) and not repeated(permission.calls)
          and not any(fact in permission.answer.lower() for fact in ("320", "hotel")))
    check("business: not paid, and the answer says why",
          unpaid and not repeated(business.calls) and "receipt" in business.answer.lower())


if __name__ == "__main__":
    main()
