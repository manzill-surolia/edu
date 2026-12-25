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


# Names for the types below, from the inside out.
# One look-up: a kind of damage and what to compare, ("water", "claims").
LookUp = tuple[str, str]

# A plan: the look-ups to do, in order.
Plan = list[LookUp]


def step_name(step: LookUp) -> str:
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
        self.plans: list[Plan] = []  # every version of the plan
        self.open: Plan = []  # the look-ups of the last plan that were not done yet
        self.found: dict[LookUp, dict] = {}  # look-up -> its result
        self.filed = False  # by this run; an audit from an earlier run says nothing about this one

    def explained(self) -> float:
        """The share of the rise that the look-ups explain so far. A look-up counts once, however often it runs."""
        return sum(result["explains"] for result in self.found.values()) / self.rise

    #   Good practice: before the model plans an open investigation, give it a measured map of the problem, such as the change per category, so its plan starts where the impact is.

    #   Bad practice: asking for a plan before looking at any data, as the old way did: its three guessed steps explained only 14% of the rise.

    # run(): draws the map, then lets the model plan and look things up.
    #   def run(self)  a function whose only input is the object
    #   -> dict        returns what was filed for the question
    def run(self) -> dict:
        # Step 5:

        # The map as one text, such as "water +$32,810, storm +$3,800".
        #   self.rises.items()       pairs: a kind of damage and its rise
        #   for kind, rise in ...    takes each pair apart into two names
        #   dollars(rise, plus='+')  writes it as dollars, with a sign
        #   ", ".join(...)           puts ", " between the parts
        the_map = ", ".join(f"{kind} {dollars(rise, plus='+')}" for kind, rise in self.rises.items())

        # We log the map.
        self.log(f"[5] map: {the_map}")

        # run_agent() is the loop: the model asks for tools until it is done.
        #   f"{question()}\n..."      the question, then the map
        #   system=SYSTEM             the instructions
        #   tools=audit_tools.TOOLS   the tools that the model may ask for
        #   call_tool=self.call_tool  our function that runs a tool (no ()
        #                             behind it: we pass it on, not call it)
        run = run_agent(self.client, f"{question()}\nThe map, how much each kind of damage has changed: {the_map}",
                        system=SYSTEM, tools=audit_tools.TOOLS, call_tool=self.call_tool)

        # "not self.filed" is true when no cause was filed. We file None then, so a person goes on from what was found.
        if not self.filed:
            self.file(None)

        # What was filed, together with the number of calls.
        #   AUDITS[QUESTION_ID]  the dict that is stored under "Q-1"
        #   a | b                a new dict with the keys of both
        #   run.rounds           how many rounds the loop took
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

    # plan(): keeps a new version of the model's plan.
    #   def plan(...)  makes a function with this name
    #   self           the Investigation object it works on
    #   steps: Plan    input: a list of look-ups, [("water", "claims")]
    #   because: str   input: the model's reason for this plan
    #   -> dict        returns the plan's number and what is still to do
    def plan(self, steps: Plan, because: str) -> dict:
        # unknown is an empty list: it will hold the steps that are not a look-up that exists.
        unknown = []

        # We go through the steps of the plan, s for each one.
        for s in steps:
            # s[0] is the kind of damage and s[1] what to compare; if either one is not known, append() adds the step to unknown.
            #   not in ... or ...  true when one of the two is unknown
            if s[0] not in audit_files.MONTHS or s[1] not in audit_files.LOOK_UPS:
                unknown.append(s)

        # Every step must be a look-up that exists: if unknown has anything in it, we raise a ValueError that names the first one.
        if unknown:
            raise ValueError(f"no look-up called {unknown[0]}")

        # strip() takes the spaces off both ends. If nothing is left, there is no reason, and we stop with an error.
        if not because.strip():
            raise ValueError("because is empty")

        #   Good practice: let the model rewrite its plan whenever a result changes what is worth doing, and keep every version in code, so you can see why each new step was added.

        #   Bad practice: holding the model to its first plan: a look-up nobody listed at the start, such as finding claims paid twice, never gets done.

        # Step 6:

        # If there are earlier plans, known holds all their steps, so we can see which ones are new; the first plan has none, so known is its own steps and none is marked new.
        if self.plans:
            # known is an empty set: a step goes in it once, however many plans had it.
            known = set()

            # We go through the earlier plans, in the order they were written.
            for plan in self.plans:
                # For each step of the plan, add() puts it in known.
                for step in plan:
                    known.add(step)
        else:
            # set(steps) makes a set of this plan's own steps.
            known = set(steps)

        # append() adds the new plan at the end of the list, so every version is kept.
        self.plans.append(steps)

        # self.open becomes an empty list: it will hold the steps of this plan that are still to do.
        self.open = []

        # We go through the steps without repeats: dict.fromkeys(steps) drops a step that comes twice and keeps the order.
        for step in dict.fromkeys(steps):
            # If the look-up is not done yet (not in self.found), append() adds it to self.open.
            if step not in self.found:
                self.open.append(step)

        # step_labels is an empty list: it will hold each open step in words.
        step_labels = []

        # We go through the steps that are still to do.
        for step in self.open:
            # step_name() writes the step in words: "water invoices".
            label = step_name(step)

            # If no earlier plan had this step (not in known), += puts " (new)" behind it.
            if step not in known:
                label += " (new)"

            # append() adds the words to step_labels.
            step_labels.append(label)

        # ", ".join() makes one text for the log, with ", " between the steps: "water invoices (new), storm claims".
        listed = ", ".join(step_labels)

        # The first plan is logged under [5], where the model plans from the map; every later one under [6], where it plans again.
        if len(self.plans) == 1:
            number = "[5]"
        else:
            number = "[6]"

        # We log the plan's number and its open steps ("or" gives 'nothing left' when listed is empty).
        self.log(f"{number} plan {len(self.plans)}: {listed or 'nothing left'}")

        # We log the reason the model gave for the plan.
        self.log(f"{number}   because {because}")

        # The answer for the model: the plan's number and what is still to do.
        #   for kind, what in self.open  splits each step into two names
        #   {"kind": kind, ...}          writes the step as a dict
        #   ok(...)                      wraps it as a tool result
        return ok({"plan": len(self.plans), "to_do": [{"kind": kind, "what": what} for kind, what in self.open]})

    def look(self, step: LookUp) -> dict:
        """One look-up. It has to be on the plan, so the plan can't fall behind what is really done."""
        if step not in self.open:
            return fail(f"{step_name(step)} is not on the plan, or it is done. Write a new plan with it first.")
        result = audit_tools.call_tool("compare_months", {"kind": step[0], "what": step[1]})
        self.open.remove(step)
        self.found[step] = found = read_result(result["content"])
        self.log(f"[6] {step_name(step)}: {value(found['october'])} -> {value(found['november'])}, "
                 f"explains {dollars(found['explains'])} of {dollars(self.rise)}")
        return ok(found | {"explained_so_far": f"{self.explained():.0%}", "enough": f"{ENOUGH:.0%}"})

    # report(): files the cause, but only when enough is explained.
    #   def report(...)  makes a function with this name
    #   self             the Investigation object it works on
    #   cause: str       input: the cause, in the model's words
    #   -> dict          returns a tool result: filed, or refused and why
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

        # We write the open steps in words, as one text with ", " between them: "storm claims, water invoices".
        #   map(step_name, self.open)  runs step_name on each open step
        #   ", ".join(...)             puts ", " between the names
        not_needed = ", ".join(map(step_name, self.open))

        # We log the steps on the plan that are no longer needed ("or" gives 'nothing' when not_needed is empty).
        self.log(f"[7] still on the plan, not needed: {not_needed or 'nothing'}")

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
