"""
Adaptive plan: map, plan, look, plan again; stop when enough is explained.

Nobody can write the steps for "why did payouts rise?" beforehand.
  - The second step depends on what the first one finds.
Claude makes the plan.
  - Code draws the map and keeps every version of the plan.
  - Code decides when the work is done.
"""

from __future__ import annotations

from backend import audit_files, store
from loop.agent_loop import quiet, run_agent
from tools import audit_tools
from tools.claim_tools import fail, ok, read_result

QUESTION_ID = "Q-1"
ENOUGH = 0.80  # the work ends when this share of the rise is explained, not when the plan is empty

SYSTEM = f"""You answer open questions at the audit desk of Brightwater Insurance, a small insurer for homes and shops. Nobody \
knows the cause yet, and the obvious guess can be wrong.

The message has a map of the numbers. Start from it with a short plan. After each look-up ask yourself what it rules out and \
what it suggests, and write a new plan when it changes what is worth doing next. A look-up that you didn't think of at the \
start is welcome.

Stop as soon as {ENOUGH:.0%} of the rise is explained: report the cause. When no look-up is left that could help, say so."""


def step_name(step: tuple[str, str]) -> str:
    return " ".join(step).replace("_", " ")


def value(number: float) -> str:
    """A count as it is, an average invoice in dollars."""
    return f"${number:,.0f}" if isinstance(number, float) else str(number)


def dollars(amount: float, plus: str = "") -> str:
    return f"{'-' if amount < 0 else plus}${abs(amount):,.0f}"


class Investigation:
    """One open question. What was planned and found is kept here, not only in Claude's words."""

    def __init__(self, client, log=quiet):
        self.client, self.log = client, log
        self.rises = audit_files.rise_by_kind()
        self.rise = sum(self.rises.values())
        self.plans: list[list[tuple[str, str]]] = []  # every version of the plan
        self.open: list[tuple[str, str]] = []  # the look-ups of the last plan that were not done yet
        self.found: dict[tuple[str, str], dict] = {}  # look-up -> its result
        self.filed = False  # by this run; an audit from an earlier run says nothing about this one

    def explained(self) -> float:
        """The share of the rise that the look-ups explain so far. A look-up counts once, however often it runs."""
        return sum(result["explains"] for result in self.found.values()) / self.rise

    def run(self) -> dict:
        # Step 5: Draw the map in code first, then let Claude plan from it.
        #   Why: a plan made before the map is only a list of guesses.
        #   - Code adds up the rise for each kind of damage, with no call to Claude.
        the_map = ", ".join(f"{kind} {dollars(rise, plus='+')}" for kind, rise in self.rises.items())
        self.log(f"[5] map: {the_map}")
        run = run_agent(self.client, f"{question()}\nThe map, how much each kind of damage has changed: {the_map}",
                        system=SYSTEM, tools=audit_tools.TOOLS, call_tool=self.call_tool)

        if not self.filed:  # it ended without a cause: a person goes on from what was found
            self.file(None)
        return store.AUDITS[QUESTION_ID] | {"calls": run.rounds}

    def call_tool(self, name: str, args: dict) -> dict:
        try:
            if name == "write_plan":
                return self.plan([(step["kind"], step["what"]) for step in args["steps"]], args["because"])
            if name == "compare_months":
                return self.look((args["kind"], args["what"]))
            if name == "report_cause":
                return self.report(args["cause"])
            return fail(f"no tool called {name}")
        except KeyError as missing:
            return fail(f"the input has no {missing}")
        except (AttributeError, TypeError, ValueError) as problem:
            return fail(f"the input is not usable: {problem}")

    def plan(self, steps: list[tuple[str, str]], because: str) -> dict:
        if unknown := [s for s in steps if s[0] not in audit_files.MONTHS or s[1] not in audit_files.LOOK_UPS]:
            raise ValueError(f"no look-up called {unknown[0]}")
        if not because.strip():
            raise ValueError("because is empty")
        # Step 6: Let Claude plan again when a result changes what is worth doing.
        #   Why: a plan is a guess until the first result is in.
        #   - Some steps fall away.
        #   - Others appear that nobody could have listed at the start.
        known = {step for plan in self.plans for step in plan} if self.plans else set(steps)
        self.plans.append(steps)
        self.open = [step for step in dict.fromkeys(steps) if step not in self.found]
        listed = ", ".join(step_name(step) + (" (new)" if step not in known else "") for step in self.open)
        number = "[5]" if len(self.plans) == 1 else "[6]"
        self.log(f"{number} plan {len(self.plans)}: {listed or 'nothing left'}")
        self.log(f"{number}   because {because}")
        return ok({"plan": len(self.plans), "to_do": [{"kind": kind, "what": what} for kind, what in self.open]})

    def look(self, step: tuple[str, str]) -> dict:
        """One look-up. It has to be on the plan, so the plan can't fall behind what is really done."""
        if step not in self.open:
            return fail(f"{step_name(step)} is not on the plan, or it is done. Write a new plan with it first.")
        result = audit_tools.call_tool("compare_months", {"kind": step[0], "what": step[1]})
        self.open.remove(step)
        self.found[step] = found = read_result(result["content"])
        self.log(f"[6] {step_name(step)}: {value(found['october'])} -> {value(found['november'])}, "
                 f"explains {dollars(found['explains'])} of {dollars(self.rise)}")
        return ok(found | {"explained_so_far": f"{self.explained():.0%}", "enough": f"{ENOUGH:.0%}"})

    def report(self, cause: str) -> dict:
        if not cause.strip():
            raise ValueError("cause is empty")
        if self.filed:
            return fail("The cause is filed already. Only your last sentence is left.")
        # Step 7: End the work when the result explains enough, not the plan.
        #   Why: below the goal a cause is only one more guess.
        #   - Code adds up what the look-ups explain; too little goes back.
        #   - From the goal on, the rest of the plan is not needed.
        share = self.explained()
        if share < ENOUGH:
            self.log(f"[7] cause refused: only {share:.0%} is explained")
            return fail(f"Not filed: the look-ups explain {share:.0%} of the rise, and {ENOUGH:.0%} is needed. Go on with the plan.")
        self.log(f"[7] {share:.0%} is explained, {ENOUGH:.0%} is enough")
        self.log(f"[7] still on the plan, not needed: {', '.join(map(step_name, self.open)) or 'nothing'}")
        self.file(cause)
        return ok({"filed": QUESTION_ID})

    def file(self, cause: str | None) -> None:
        """The evidence comes from the look-ups, whatever Claude writes as the cause."""
        self.filed = True
        store.file_audit(QUESTION_ID, {"cause": cause, "explained": self.explained(), "evidence": list(self.found.values()),
                                       "not_done": [step_name(step) for step in self.open]})


def question() -> str:
    before, after = (sum(audit_files.paid_out(month).values()) for month in ("october", "november"))
    return f"Payouts rose from ${before:,.0f} in October to ${after:,.0f} in November. Why?"
