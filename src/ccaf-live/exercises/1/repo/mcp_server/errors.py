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

#   Good practice: Map every failure your tool can raise to one category (transient, validation, permission, business), so Claude can tell retry, fix, refuse and explain apart.

#   Bad practice: Putting every failure in one bucket, or calling a rule's no a validation error: Claude retries what can't change, or tries to fix input that was fine.

# Step 1:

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

    #   Good practice: Tell Claude in the system prompt what to do for each kind of error, starting with: retry a transient error only while isRetryable is true.

    #   Bad practice: Sending the error fields with no instruction: Claude may give up at the first timeout, or keep retrying after isRetryable turns false.

    # Step 4:

    "transient": "if isRetryable is true, make the same call again. If it is false, stop: they can try later.",

    #   Good practice: Tell Claude to correct a bad input, for example by searching for the right id, and name the tool that finds it in the error's description.

    #   Bad practice: Retrying a validation error unchanged: an id that doesn't exist fails the same way every time, and each try wastes a round.

    # Step 5:

    "validation": "correct the input, for example find the right id with search_expenses.",

    #   Good practice: On a permission error, have Claude say only that there is no access, and keep the error itself free of the record's details.

    #   Bad practice: A polite refusal that repeats what it shouldn't, such as the amount of someone else's claim: the user learns what access control was meant to hide.

    # Step 6:

    "permission": "say that they have no access. Give away no details of the claim, such as its amount.",

    #   Good practice: On a business-rule error, have Claude name the rule and the step that would make it work, such as adding a receipt, instead of retrying or just saying no.

    #   Bad practice: Treating a rule's no like an outage and retrying, or replying only "it failed": the rule won't change, and the user doesn't learn how to fix it.

    # Step 7:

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


#   Good practice: Return a tool failure as a result with isError set and a JSON body (errorCategory, isRetryable, a plain sentence), so Claude can choose its next move.

#   Bad practice: Returning "Operation failed" or a raw exception: Claude can't tell an outage from a wrong id or a rule, so it guesses.

def fail(category: str, retryable: bool, description: str) -> dict:
    # Step 2:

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

        #   Good practice: Cap retries of the same failing call in code, then answer "not retryable", because Claude may keep retrying a long outage, one round each time.

        #   Bad practice: Leaving retries to Claude with no cap: during a long outage it can repeat the same call until the loop's round limit, and each try still fails.

        # Step 3:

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
