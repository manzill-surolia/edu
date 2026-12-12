"""1A.07 · Choosing the Right Architecture

Problem: Teams reach for an agent when a single call or a fixed workflow would be
cheaper, faster and easier to trust, or they build one for a task where its
mistakes can't be undone.

Solution: A decision framework written as code. Start with the simplest thing
that could work and move up a level only when that level fails: a single call,
then a fixed workflow, then an agent. Before you build an agent, check that it
clears four bars: complexity, value, viability and cost of error.

Flow:
  Pick a level: one step = single call -> fixed steps = workflow -> open-ended = agent candidate
  Agent bars:   errors caught? -> model capable? -> worth the cost? -> all yes = agent

Run: python 1A.07.py (offline, standard library only).
"""

# Standard library only: a dataclass describes each task.
from dataclasses import dataclass


# The questions to answer about a task before you choose its architecture.
@dataclass
class Task:
    name: str               # what the task is
    one_step: bool          # one input, one output (classify, extract)?
    steps_known: bool       # could you write every step down before starting?
    worth_the_cost: bool    # VALUE: is the result worth more tokens and latency?
    model_capable: bool     # VIABILITY: has Claude shown it can do this kind of task?
    errors_caught: bool     # COST OF ERROR: will tests, review or rollback catch it?


# The framework: try each level in order and stop at the first one that fits.
def choose_architecture(t: Task) -> tuple[str, str]:
    """Returns (architecture, reason). Each level is tried before the next."""
    if t.one_step:      # Step 1: one step = single call
        return "single call", "one input, one output: no orchestration needed"
    if t.steps_known:   # Step 2: fixed steps = workflow
        return "workflow", "fixed steps: code them as a chain, router or fan-out"

    # Step 3: COMPLEXITY says an agent may help: the path depends on what it finds.
    # It still has to clear the other three bars, worst failure first. A failed
    # bar falls back to a workflow, with a person in the loop where needed.
    if not t.errors_caught:     # Step 4: COST OF ERROR
        return "workflow + human", "mistakes can't be undone: a person approves"
    if not t.model_capable:     # Step 5: VIABILITY
        return "workflow + human", "model isn't reliable here: keep a person in"
    if not t.worth_the_cost:    # Step 6: VALUE
        return "workflow", "not worth an agent's tokens and latency"
    # Step 7: open-ended, worth it, viable and recoverable, so build the agent.
    return "agent", "open-ended path, worth it, viable, errors recoverable"


# Five example tasks, each landing on a different outcome of the framework.
TASKS = [
    # One input, one output: a single call is enough.
    Task("Tag support emails by topic", one_step=True, steps_known=True,
         worth_the_cost=True, model_capable=True, errors_caught=True),
    # Known, fixed steps: a workflow.
    Task("Weekly sales report from three fixed queries", one_step=False,
         steps_known=True, worth_the_cost=True, model_capable=True,
         errors_caught=True),
    # Open-ended, and mistakes get caught: an agent.
    Task("Fix a failing test in an unfamiliar repo", one_step=False,
         steps_known=False, worth_the_cost=True, model_capable=True,
         errors_caught=True),  # tests and code review catch mistakes
    # Open-ended, but mistakes can't be undone: keep a person in.
    Task("Approve wire transfers on its own", one_step=False, steps_known=False,
         worth_the_cost=True, model_capable=True,
         errors_caught=False),  # a sent wire can't be pulled back
    # Open-ended, but not worth an agent's cost: a workflow.
    Task("Search the web for the cheapest stapler", one_step=False,
         steps_known=False, worth_the_cost=False, model_capable=True,
         errors_caught=True),  # saving $2 doesn't pay for an agent run
]

# Print the architecture each task gets, and why.
if __name__ == "__main__":
    for task in TASKS:
        # Run the framework on this task.
        arch, why = choose_architecture(task)
        print(f"{task.name:46} {arch:17} {why}")  # name, architecture, reason
