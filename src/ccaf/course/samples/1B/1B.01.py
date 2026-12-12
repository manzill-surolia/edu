"""1B.01 · Breaking Complex Goals Into Actionable Subtasks

Problem: A goal like "write a one-page market brief on e-bikes in Germany" is too
big for one focused call: a single prompt has to research, analyse and write at
once, nothing says which part must happen first, and nothing says what each part
must hand on to the next.

Solution: An orchestrator asks Claude for a plan as structured output, then runs
the subtasks in dependency order (code rejects a plan with a cycle). Each subtask
has a goal, inputs, an output contract and its dependencies. A worker call gets
only its own goal plus an explicit handoff of the outputs it depends on, and the
orchestrator assembles the final result.

Flow:
  Plan:     big goal -> Claude plans subtasks -> sort by dependencies
  Run each: next subtask -> pass dependency outputs -> worker meets its contract ↺
  Assemble: all outputs -> orchestrator combines them

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json carries the plan and the handoffs as text.
import json

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# One model and one client, shared by the planner, the workers and the assembler.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from the environment

# One subtask: what to do, what it needs, what it must return (its output
# contract) and which subtasks have to finish first.
SUBTASK = {
    "type": "object",
    "properties": {
        "id": {"type": "string"},  # s1, s2, ...
        "goal": {"type": "string"},  # one focused job
        "inputs": {"type": "array", "items": {"type": "string"}},  # needs from outside
        "output_contract": {"type": "string"},  # exactly what it must return
        "depends_on": {"type": "array", "items": {"type": "string"}},  # ids that run first
    },
    "required": ["id", "goal", "inputs", "output_contract", "depends_on"],  # all five
    "additionalProperties": False,
}
# The whole plan: a list of subtasks. Structured output guarantees this shape.
PLAN_SCHEMA = {
    "type": "object",
    "properties": {"subtasks": {"type": "array", "items": SUBTASK}},  # one per subtask
    "required": ["subtasks"],
    "additionalProperties": False,  # nothing but the list
}


# Every call in this file goes through ask(): one prompt in, the reply's text out.
def ask(prompt: str, **options: dict) -> str:
    """One model call. Returns its text."""
    response = client.messages.create(
        model=MODEL,
        max_tokens=16000,
        messages=[{"role": "user", "content": prompt}],  # a single user prompt
        **options,  # e.g. output_config for the structured plan
    )
    # A cut-off reply would hand broken work to the next step, so stop here.
    if response.stop_reason != "end_turn":
        raise RuntimeError(f"stopped early: {response.stop_reason}")
    return "".join(b.text for b in response.content if b.type == "text")  # text only


# DECOMPOSE: the orchestrator turns one big goal into a few actionable subtasks.
def plan(goal: str) -> list[dict]:
    # Step 2: Claude splits the goal into subtasks, each with an output contract.
    text = ask(  # the planning prompt, then the goal itself
        "Break this goal into 3-5 subtasks, each small enough for one focused call. "
        "Use ids s1, s2, ... In inputs, list what a subtask needs from outside the "
        "plan. In depends_on, list the subtasks whose output it needs.\n\n"
        f"Goal: {goal}",  # the one big goal to break down
        # Structured output: the reply is guaranteed to parse and match PLAN_SCHEMA.
        output_config={"format": {"type": "json_schema", "schema": PLAN_SCHEMA}},
    )
    return json.loads(text)["subtasks"]  # the list of subtask dicts


# Step 3: a subtask may only run once everything it depends on has finished.
def dependency_order(subtasks: list[dict]) -> list[dict]:
    """Put every subtask after the ones it depends on. Rejects cycles."""
    by_id = {s["id"]: s for s in subtasks}  # look up a subtask by its id
    order: list[str] = []  # ids in the order they can run
    # Each pass adds every subtask whose dependencies are already in the order.
    while len(order) < len(by_id):
        ready = [i for i, s in by_id.items()
                 if i not in order and all(d in order for d in s["depends_on"])]
        # Nothing ready but work left: a cycle, or a dependency on a missing id.
        if not ready:
            raise ValueError("plan has a cycle or depends on an unknown subtask")
        order += ready  # these can run now
    return [by_id[i] for i in order]  # the subtasks themselves, in run order


# Step 6: one focused worker call per subtask.
def run_subtask(task: dict, handoff: dict[str, str]) -> str:
    # WORKER: its own goal and contract plus the handoff. It never sees the whole
    # plan, so it cannot drift into another subtask's job.
    return ask(
        f"Task: {task['goal']}\n"  # its one job
        f"Inputs: {', '.join(task['inputs']) or 'none'}\n"  # outside inputs it needs
        f"Return only: {task['output_contract']}\n\n"  # the output contract
        f"Handoff from earlier subtasks:\n{json.dumps(handoff, indent=2)}"  # step 5
    )


# The orchestrator: plan, run every subtask in order with its handoff, then assemble.
def orchestrate(goal: str) -> str:
    outputs: dict[str, str] = {}  # subtask id -> its output, filled as tasks finish
    # Steps 2-3: plan the subtasks and sort them. Step 4: take them one at a time.
    for task in dependency_order(plan(goal)):
        # Step 5, EXPLICIT HANDOFF: only the outputs this subtask said it depends on.
        handoff = {dep: outputs[dep] for dep in task["depends_on"]}
        # Show the run order: each subtask and the ones it waited for.
        print(f"  {task['id']} <- {', '.join(task['depends_on']) or '-'}: "
              f"{task['goal']}")
        outputs[task["id"]] = run_subtask(task, handoff)  # Step 6, then ↺ step 4
    # Steps 7-8, ASSEMBLE: the orchestrator, not a worker, owns the final result.
    return ask(
        f"Goal: {goal}\n\nCombine these subtask outputs into the final answer. "
        f"Add no new claims.\n\n{json.dumps(outputs, indent=2)}"  # every output, by id
    )


# Step 1: one big goal goes in when the file is run directly.
if __name__ == "__main__":
    print(orchestrate("Write a one-page market brief on e-bikes in Germany for a "
                      "retailer deciding whether to stock them."))
