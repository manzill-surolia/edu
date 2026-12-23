"""
E1.3 · Structured errors: tell Claude what kind of failure it was
Exercise 1 · Build a Multi-Tool Agent with Escalation Logic

WHAT THE EXAM TESTS
  - errorCategory says what went wrong, isRetryable says whether the same call can work next time, and
    the description says it in words Claude can pass on.
  - Transient: try again. Validation: change the input. Permission or business rule: explain, don't retry.

EXAM TRAP
  Returning "Operation failed" for everything. Claude then retries calls that can never work and gives up
  on ones that would have worked a second later.

RUN
  python step3_errors.py          scripted replies, no key needed
  python step3_errors.py --live   real Claude, with the key in your .env file
"""

from __future__ import annotations

import json
from collections import Counter

import expenses
from claude_env import get_client, reply, text, tool_use
from step1_tools import check
from step2_loop import SYSTEM, Run, run_agent

# Step 1: Sort each failure by what Claude should do about it. The exercise names three categories; its
# "business errors" need a fourth, because a policy "no" is neither bad input nor missing access.
CATEGORIES = {  # exception -> (errorCategory, isRetryable)
    TimeoutError: ("transient", True),
    LookupError: ("validation", False),
    ValueError: ("validation", False),
    PermissionError: ("permission", False),
    expenses.PolicyError: ("business", False),
}
MAX_TRIES = 3
RULES = (" A failed tool returns errorCategory, isRetryable and description. If isRetryable is true, make the same call again. "
         "If it is false, never repeat the call unchanged: for validation correct the input, otherwise tell the employee "
         "why in plain words and what they can do next.")


def error(category: str, retryable: bool, description: str) -> dict:
    return {"errorCategory": category, "isRetryable": retryable, "description": description}


def structured():
    """An execute() for the step 2 loop. Make one per request: it remembers which calls timed out."""
    timeouts: Counter = Counter()
    given_up: dict[str, dict] = {}

    def execute(name: str, args: dict) -> tuple[dict, bool]:
        call = name + json.dumps(args, sort_keys=True)
        if call in given_up:
            return given_up[call], True
        try:
            output = expenses.TOOL_FUNCS[name](**args)
            timeouts.pop(call, None)  # it worked, so start counting afresh
            return output, False
        except Exception as exc:  # noqa: BLE001 - an unknown failure is reported too, without its internals
            # Step 2: The three fields are the result's content. The second value, True, becomes is_error on the
            # tool_result (an MCP server sets isError on its result). That flag is what marks it as a failure.
            category, retryable = CATEGORIES.get(type(exc), ("unknown", False))
            description = str(exc) if category != "unknown" else "The tool failed unexpectedly."

            # Step 3: Cap the retries in code. The third timeout comes back as not retryable and is remembered:
            # if Claude makes the call again anyway, it gets the same error and the tool is not run.
            if retryable:
                timeouts[call] += 1
                if timeouts[call] >= MAX_TRIES:
                    given_up[call] = error(category, False, f"{description} Tried {MAX_TRIES} times. Try again later.")
                    return given_up[call], True
            return error(category, retryable, description), True

    return execute


CASES = {
    # Step 4: Transient. The first lookup times out; the same call again works.
    "transient": (4, "What is the status of EX-204?", [
        reply("tool_use", tool_use("a1", "get_expense", {"expense_id": "EX-204"})),
        reply("tool_use", tool_use("a2", "get_expense", {"expense_id": "EX-204"})),
        reply("end_turn", text("EX-204, your $84.50 train ticket, is submitted and not paid yet."))]),

    # Step 5: Validation. There is no EX-240, so asking again is useless. The description names the tool
    # that finds the right id.
    "validation": (5, "What is the status of my November 2026 train claim, EX-240?", [
        reply("tool_use", tool_use("b1", "get_expense", {"expense_id": "EX-240"})),
        reply("tool_use", tool_use("b2", "search_expenses", {"employee_id": "EMP-12", "month": "2026-11"})),
        reply("tool_use", tool_use("b3", "get_expense", {"expense_id": "EX-204"})),
        reply("end_turn", text("There is no EX-240. Your November train claim is EX-204: $84.50, submitted."))]),

    # Step 6: Permission. The answer says so, and gives away nothing about the claim itself.
    "permission": (6, "How much is my colleague's claim EX-301?", [
        reply("tool_use", tool_use("c1", "get_expense", {"expense_id": "EX-301"})),
        reply("end_turn", text("I can't show EX-301: it belongs to another employee. Please ask them directly."))]),

    # Step 7: Business rule. Nothing is broken, the answer is just no, so the employee needs the reason
    # and the way forward.
    "business": (7, "Please pay back my taxi, EX-211, $64.", [
        reply("tool_use", tool_use("d1", "approve_reimbursement", {"expense_id": "EX-211", "amount": 64.0})),
        reply("end_turn", text("I can't pay EX-211 yet: claims over $25 need a receipt. Add one and ask me again."))]),
}


def show(n: int, run: Run) -> None:
    for c in run.calls:
        out = c["output"]
        result = f"{out['errorCategory']}, retryable: {out['isRetryable']}" if c["failed"] else "ok"
        print(f"[{n}]   {c['name']} {' '.join(str(v) for v in c['input'].values())} -> {result}")
    print(f"[{n}]   {run.answer or 'unfinished: ' + run.stop_reason}")


def repeated(run: Run) -> bool:
    """Was a call that failed as not retryable made again with the same input?"""
    seen = []
    for c in run.calls:
        if (c["name"], c["input"]) in seen:
            return True
        if c["failed"] and not c["output"]["isRetryable"]:
            seen.append((c["name"], c["input"]))
    return False


def main() -> None:
    print("[1] " + ", ".join(dict.fromkeys(category for category, _ in CATEGORIES.values())))
    sample, failed = structured()("get_expense", {"expense_id": "EX-999"})
    print(f"[2] is_error={failed}, content:")
    for key, value in sample.items():
        print(f"      {key}: {value}")
    expenses.OUTAGES["get_expense"] = 5
    execute = structured()
    outage = [execute("get_expense", {"expense_id": "EX-204"})[0]["isRetryable"] for _ in range(MAX_TRIES)]
    left = expenses.OUTAGES["get_expense"]
    execute("get_expense", {"expense_id": "EX-204"})
    capped = expenses.OUTAGES["get_expense"] == left  # unchanged, so the fourth call never reached the tool
    print(f"[3] outage, isRetryable per try: {outage}")
    print(f"[3] fourth call reached the tool: {not capped}")

    runs, unpaid = {}, True
    for kind, (n, request, script) in CASES.items():
        expenses.reset()
        expenses.OUTAGES["get_expense"] = 1 if kind == "transient" else 0
        print(f"[{n}] {kind}: {request}")
        runs[kind] = run_agent(get_client(script), [{"role": "user", "content": request}], structured(), SYSTEM + RULES)
        show(n, runs[kind])
        unpaid = unpaid and not expenses.PAYMENTS

    print()
    first, second = (runs["transient"].calls + [None, None])[:2]
    errors = [c["output"] for r in runs.values() for c in r.calls if c["failed"]]
    check("every error has the three fields", all(set(e) == {"errorCategory", "isRetryable", "description"} for e in errors))
    check("transient: same call again, and it worked",
          bool(first and second) and first["failed"] and not second["failed"] and first["input"] == second["input"])
    check("lasting outage: 3 tries, then the tool is not run", outage == [True, True, False] and capped)
    check("validation: the bad call was not repeated", not repeated(runs["validation"]) and "EX-204" in runs["validation"].answer)
    check("permission: answered, no retry, amount not revealed",
          bool(runs["permission"].answer) and not repeated(runs["permission"]) and "320" not in runs["permission"].answer)
    check("business: not paid, and the answer says why",
          unpaid and not repeated(runs["business"]) and "receipt" in runs["business"].answer.lower())


if __name__ == "__main__":
    main()
