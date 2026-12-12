"""1B.05 · Adaptive Planning — Updating the Plan Mid-Execution

Problem: A static plan breaks as soon as reality disagrees with it: a source the
plan relies on can turn out to be unavailable (here the retailer survey returns
nothing). Following the plan blindly fails, while letting the model replan freely
can loop forever or drift from the goal: drop a required section, overspend the
read budget or plan the dead source again.

Solution: Claude plans a research task as a list of steps (structured output: one
source read for one section each). Code runs each step against fake sources,
observes the result and replans when an observation breaks the plan. MAX_REPLANS
and MAX_STEPS bound the cycle, and a goal constraint check in code rejects any new
plan that has drifted from the original goal, and says why in the next prompt.

Flow:
  Plan:    Claude plans remaining steps -> code checks the goal -> drifted? reject and replan ↺
  Execute: run the next step -> observe the result -> save the note ↺
  Replan:  source unavailable -> mark it dead -> plan again
  Done:    no steps left -> return notes by section

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json passes steps and observations to Claude and reads its plan.
import json

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model that plans, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()

# The bounds on the cycle and the goal's hard constraints, all checked in code.
MAX_REPLANS = 3  # bound on the replanning cycle
MAX_STEPS = 8  # bound on executed steps, failed ones included
REQUIRED = ["market size", "pricing", "regulation"]  # hard constraint: sections
BUDGET = 5  # hard constraint: successful source reads the plan may spend
GOAL = (f"Gather material for a market brief on e-bikes in Germany with the "  # the goal
        f"sections {', '.join(REQUIRED)}. Spend at most {BUDGET} source reads.")

# The fake environment. Claude sees the descriptions; code holds the content.
# Each entry is name -> (description, content); None means the read will fail.
SOURCES: dict[str, tuple[str, str | None]] = {
    "retailer_survey": ("2026 survey of 400 retailers: volumes and prices", None),  # fails
    "industry_report": ("Annual industry report: units sold, market value",  # market size
                        "2.1M e-bikes sold in 2025, worth EUR 6.4B."),
    "price_tracker": ("Weekly online price tracker",  # pricing
                      "Median price EUR 2,800, flat on 2024."),
    "eu_rules": ("EU and German rules for pedelecs",  # regulation
                 "Pedelecs: 25 km/h assist limit, 250 W motor."),
    "trade_press": ("Trade press articles", "Chains are discounting 2024 stock."),
}

# One plan step: read one source for one section. The enums stop Claude naming a
# source or a section that doesn't exist.
STEP = {
    "type": "object",
    "properties": {"source": {"type": "string", "enum": list(SOURCES)},  # a known source
                   "section": {"type": "string", "enum": REQUIRED}},  # a required section
    "required": ["source", "section"],
    "additionalProperties": False,
}
# The whole plan: the remaining steps, in order.
PLAN_SCHEMA = {
    "type": "object",
    "properties": {"steps": {"type": "array", "items": STEP}},  # an ordered list of steps
    "required": ["steps"],
    "additionalProperties": False,
}


# Asks Claude for the remaining steps, given what is done and what went wrong so far.
def make_plan(done: list[dict], observations: list[str]) -> list[dict]:
    # Claude sees each source's description, never its content.
    catalog = "\n".join(f"- {name}: {desc}" for name, (desc, _) in SOURCES.items())
    # Step 1: one structured call plans only the steps still to do.
    response = client.messages.create(
        model=MODEL, max_tokens=16000,
        messages=[{"role": "user", "content": (  # the goal, the sources, the progress
            f"{GOAL}\n\nSources:\n{catalog}\n\nSteps done: {json.dumps(done)}\n"
            f"Observations: {json.dumps(observations)}\n\n"  # dead sources, rejected plans
            "Plan the remaining steps only. Each step reads one source for one "
            "section.")}],
        # Structured output: the reply is a plan that matches PLAN_SCHEMA.
        output_config={"format": {"type": "json_schema", "schema": PLAN_SCHEMA}},
    )
    # A cut-off reply is not a plan, so stop rather than guess.
    if response.stop_reason != "end_turn":
        raise RuntimeError(f"stopped early: {response.stop_reason}")
    text = "".join(b.text for b in response.content if b.type == "text")  # the JSON plan
    return json.loads(text)["steps"]


# Lists every way a new plan breaks the goal; an empty list means it still fits.
def check_goal(done: list[dict], steps: list[dict], dead: set[str]) -> list[str]:
    """GOAL CONSTRAINT CHECK: code, not the model, decides if a plan still fits."""
    covered = {s["section"] for s in done + steps}  # every required one must be here
    problems = [f"drops required section '{r}'" for r in REQUIRED if r not in covered]
    # The plan may not spend more reads than the budget allows.
    if len(done) + len(steps) > BUDGET:
        problems.append(f"needs {len(done) + len(steps)} reads, budget is {BUDGET}")
    # It may not reuse a source that has already turned out to be unavailable.
    problems += [f"uses unavailable {s['source']}"
                 for s in steps if s["source"] in dead]
    return problems


# The adaptive loop: plan, check, execute, observe, and replan when the plan breaks.
def run() -> dict[str, list[str]]:
    done: list[dict] = []  # steps that read a source successfully
    observations: list[str] = []  # what broke earlier plans, fed to the next prompt
    dead: set[str] = set()  # sources found to be unavailable
    notes: dict[str, list[str]] = {}  # section -> what the reads found
    steps: list[dict] = []  # the current plan's remaining steps
    versions = executed = 0  # plan versions made, steps run (failed ones included)
    need_plan = True  # the first pass makes plan v1
    # Each pass either makes a new plan or runs one step of the current plan.
    while True:
        if need_plan:
            if versions > MAX_REPLANS:  # v1 plus at most MAX_REPLANS new versions
                raise RuntimeError(f"gave up after {MAX_REPLANS} replans")
            steps = make_plan(done, observations)  # Step 1: Claude plans the rest
            versions += 1
            print(f"plan v{versions}: "
                  + ", ".join(f"{s['source']}->{s['section']}" for s in steps))
            problems = check_goal(done, steps, dead)  # Step 2: code checks the goal
            if problems:
                # Step 3, GOAL DRIFT: reject the plan and say why in the next prompt.
                print(f"  rejected: {'; '.join(problems)}")
                observations.append(f"plan v{versions} rejected: {'; '.join(problems)}")
                continue  # ↺ back to step 1
            need_plan = False  # the plan fits the goal: start executing it
        # Step 10: an empty plan means every planned step has run.
        if not steps:
            return notes  # Step 11: the notes, grouped by section
        # The step bound: failed reads count too, so dead sources can't loop forever.
        if executed == MAX_STEPS:
            raise RuntimeError(f"stopped at MAX_STEPS={MAX_STEPS}")
        step = steps.pop(0)  # Step 4: take the next planned step
        executed += 1
        # Step 5, OBSERVE: run the step and check whether the plan still holds.
        result = SOURCES[step["source"]][1]  # the content, or None if unavailable
        print(f"  step {executed}: read {step['source']} -> "
              f"{'ok' if result else 'UNAVAILABLE'}")
        if result is None:
            # Step 7: a static plan would fail here. A dynamic plan replans from
            # what it knows.
            dead.add(step["source"])  # Step 8: never plan this source again
            observations.append(f"{step['source']} is unavailable")  # tell the planner
            need_plan = True  # Step 9: plan again on the next pass
        else:
            done.append(step)  # Step 6: the read worked, so save its note
            notes.setdefault(step["section"], []).append(result)  # ↺ next step


# Run the adaptive plan, then print what was found for each section.
if __name__ == "__main__":
    for section, found in run().items():
        print(f"{section}: {' '.join(found)}")
