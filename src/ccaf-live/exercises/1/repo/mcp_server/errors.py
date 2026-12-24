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

# Step 1: Sort each failure by what Claude should do about it.
#   Why: each kind of failure needs a different next move.
#   - The exercise names three categories.
#   - Its "business errors" need a fourth: a policy "no" is neither
#     bad input nor missing access.
KINDS = {  # exception -> (errorCategory, isRetryable)
    TimeoutError: ("transient", True),
    ConnectionError: ("transient", True),
    LookupError: ("validation", False),
    ValueError: ("validation", False),
    PermissionError: ("permission", False),
    PolicyError: ("business", False),
}

NEXT_MOVE = {  # errorCategory -> what the system prompt tells Claude to do
    # Step 4: Retry a transient failure with the same call.
    #   Why: nothing is wrong with the call, so trying again can work.
    "transient": "if isRetryable is true, make the same call again. If it is false, stop: they can try later.",

    # Step 5: Correct the input after a validation error.
    #   Why: asking again for a claim that doesn't exist is useless.
    #   - The error names the tool that finds the right id.
    "validation": "correct the input, for example find the right id with search_expenses.",

    # Step 6: Say "no access" after a permission error, and nothing more.
    #   Why: the claim belongs to someone else.
    #   - No details of it: amount, category, status.
    "permission": "say that they have no access. Give away no details of the claim, such as its amount.",

    # Step 7: Explain the rule and the way forward after a business error.
    #   Why: nothing is broken, the answer is just no.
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
    # Step 2: Put the three fields in the content, and set isError.
    #   Why: "Operation failed" would leave Claude guessing.
    #   - isError marks the result as a failure.
    #   - The agent loop passes both on; there the flag is is_error.
    error = {"errorCategory": category, "isRetryable": retryable, "description": description}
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

        # Step 3: Cap the retries in code.
        #   Why: an outage may last, and Claude may keep trying.
        #   - The third failure comes back as not retryable, and is kept.
        #   - The same call again gets that error; the tool is not run.
        error = read_result(result)
        if error["isRetryable"]:
            self.failures[call] += 1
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
