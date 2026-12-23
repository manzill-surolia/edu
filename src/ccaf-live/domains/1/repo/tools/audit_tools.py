"""
D1.6 · The three tools for an open question: a plan, one look-up at a time, and the cause

write_plan makes the plan a piece of data that code can read. A look-up runs only when the plan has it, so the plan always
says what is being done, and every change to it is on record.
"""

from __future__ import annotations

from backend import audit_files
from tools.claim_tools import fail, ok, schema

KIND = {"type": "string", "enum": [*audit_files.MONTHS], "description": "The kind of damage"}
WHAT = {"type": "string", "enum": [*audit_files.LOOK_UPS],
        "description": "claims: how many were paid. invoices: the average invoice. paid_twice: how many claims were paid a second time"}
SENTENCE = {"type": "string"}

TOOLS = [
    {"name": "write_plan",
     "description": "Write down the look-ups that are worth doing now, the most promising one first. Use it before the first "
                    "look-up, and again after every result that changes what is worth doing: leave out what is ruled out, add what "
                    "the result suggests. The new plan replaces the old one.",
     "input_schema": schema(steps={"type": "array", "items": schema(kind=KIND, what=WHAT)},
                            because=SENTENCE | {"description": "What you know now that makes this the best plan, in one sentence"})},
    {"name": "compare_months",
     "description": "Compare October with November in one look-up. Returns both values, the dollars of the rise that they explain, "
                    "and the share that all look-ups explain so far. It runs only when the look-up is on the plan. Do one at a "
                    "time: its result can change the plan.",
     "input_schema": schema(kind=KIND, what=WHAT)},
    {"name": "report_cause",
     "description": "File the cause, once, as soon as the look-ups explain enough of the rise. What is still on the plan doesn't "
                    "have to be done then. The look-ups are added to the report as evidence.",
     "input_schema": schema(cause=SENTENCE | {"description": "What made the payouts rise and how it happened, in one or two sentences"})},
]


def call_tool(name: str, args: dict) -> dict:
    """Run the one tool that reads. The other two change the plan or end the work, so decomposition/open_question.py runs them."""
    try:
        if name == "compare_months":
            return ok(audit_files.compare(args["kind"], args["what"]))
        return fail(f"no tool called {name}")
    except KeyError as missing:
        return fail(f"the input has no {missing}")
    except (LookupError, TypeError) as problem:
        return fail(str(problem))
