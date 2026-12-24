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

    #   Good practice: before the model plans an open investigation, give it a measured map of the problem, such as the change per category, so its plan starts where the impact is.

    #   Bad practice: asking for a plan before looking at any data, as the old way did: its three guessed steps explained only 14% of the rise.

    # We define run(): it draws the map, lets the model plan and look things up, and returns (-> dict) what was filed for the question.
    def run(self) -> dict:
        # Step 5:

        # We draw the map: each kind of damage with how much it rose, written by dollars() with a plus sign, joined with ", ".
        the_map = ", ".join(f"{kind} {dollars(rise, plus='+')}" for kind, rise in self.rises.items())

        # We log the map.
        self.log(f"[5] map: {the_map}")

        # We run the loop with run_agent(): the request holds the question and the map, so the model's first write_plan starts from them; self.call_tool runs its tools.
        run = run_agent(self.client, f"{question()}\nThe map, how much each kind of damage has changed: {the_map}",
                        system=SYSTEM, tools=audit_tools.TOOLS, call_tool=self.call_tool)

        # If the run ended without a cause filed, we file None, so a person goes on from what was found.
        if not self.filed:
            self.file(None)

        # We return what store.AUDITS holds for the question, with the number of rounds added as "calls" (`a | b` merges two dicts).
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

    # We define plan(): it keeps a new version of the plan and returns (-> dict) the plan's number and the look-ups still to do.
    def plan(self, steps: list[tuple[str, str]], because: str) -> dict:
        # If any step names a kind not in audit_files.MONTHS or a look-up not in audit_files.LOOK_UPS (`:=` names the list as it tests it), we raise a ValueError naming the first one.
        if unknown := [s for s in steps if s[0] not in audit_files.MONTHS or s[1] not in audit_files.LOOK_UPS]:
            raise ValueError(f"no look-up called {unknown[0]}")

        # If the reason is empty (strip() removes the spaces), we raise a ValueError.
        if not because.strip():
            raise ValueError("because is empty")

        #   Good practice: let the model rewrite its plan whenever a result changes what is worth doing, and keep every version in code, so you can see why each new step was added.

        #   Bad practice: holding the model to its first plan: a look-up nobody listed at the start, such as finding claims paid twice, never gets done.

        # Step 6:

        # We collect every step of the earlier plans in a set (the braces are a short for loop); for the first plan, its own steps count as known.
        known = {step for plan in self.plans for step in plan} if self.plans else set(steps)

        # We append the new plan to self.plans: every version is kept, not only the latest one.
        self.plans.append(steps)

        # We keep in self.open this plan's steps not done yet, each once (dict.fromkeys drops repeats); look(step) runs only a step that is on it.
        self.open = [step for step in dict.fromkeys(steps) if step not in self.found]

        # We join the open steps' names with ", ", marking "(new)" each step no earlier plan had.
        listed = ", ".join(step_name(step) + (" (new)" if step not in known else "") for step in self.open)

        # We pick the log's number with `if ... else`: [5] for the first plan, [6] for a later one.
        number = "[5]" if len(self.plans) == 1 else "[6]"

        # We log the plan's number and its open steps, or 'nothing left'.
        self.log(f"{number} plan {len(self.plans)}: {listed or 'nothing left'}")

        # We log the reason the model gave for the plan.
        self.log(f"{number}   because {because}")

        # We return ok(...): it tells the model the plan's number and what is still to do, as a list of kind and what.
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

    # We define report(): it files the cause only when the look-ups explain enough, and returns (-> dict) a tool result that says so or refuses.
    def report(self, cause: str) -> dict:
        # If the cause is empty (strip() removes the spaces), we raise a ValueError.
        if not cause.strip():
            raise ValueError("cause is empty")

        # If a cause is filed already in this run, we return fail() with a message that only the last sentence is left.
        if self.filed:
            return fail("The cause is filed already. Only your last sentence is left.")

        #   Good practice: set a measurable goal for "enough" before an open investigation starts, and refuse a conclusion in code until the evidence reaches it.

        #   Bad practice: stopping at the first plausible cause, or only when the plan is empty: one leaves most unexplained, the other spends calls after the answer is clear.

        # Step 7:

        # We measure with self.explained() the share of the rise the look-ups explain so far.
        share = self.explained()

        # If the share is below ENOUGH, we log it and refuse the cause.
        if share < ENOUGH:
            # We log that the cause is refused, with the share as a percentage (`:.0%`).
            self.log(f"[7] cause refused: only {share:.0%} is explained")

            # We return fail(message): the cause is not filed, and the model is told to go on with the plan.
            return fail(f"Not filed: the look-ups explain {share:.0%} of the rise, and {ENOUGH:.0%} is needed. Go on with the plan.")

        # The goal is reached, so we log the share explained and the share that is enough.
        self.log(f"[7] {share:.0%} is explained, {ENOUGH:.0%} is enough")

        # We log the steps still on the plan that are no longer needed (map() runs step_name on each), or 'nothing'.
        self.log(f"[7] still on the plan, not needed: {', '.join(map(step_name, self.open)) or 'nothing'}")

        # We call file(cause): it stores the cause, with the look-ups' own results as its evidence.
        self.file(cause)

        # We return ok() with the question that was filed.
        return ok({"filed": QUESTION_ID})

    def file(self, cause: str | None) -> None:
        """The evidence comes from the look-ups, whatever Claude writes as the cause."""
        self.filed = True
        store.file_audit(QUESTION_ID, {"cause": cause, "explained": self.explained(), "evidence": list(self.found.values()),
                                       "not_done": [step_name(step) for step in self.open]})


def question() -> str:
    before, after = (sum(audit_files.paid_out(month).values()) for month in ("october", "november"))
    return f"Payouts rose from ${before:,.0f} in October to ${after:,.0f} in November. Why?"
