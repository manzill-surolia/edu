"""1B.02 · Decomposition Patterns — Hierarchical, Sequential, and Parallel

Problem: A decomposed plan can be badly shaped and still look fine: a chain of
tiny steps that each pay a handoff for almost no work (over-decomposition), one
task quietly doing several unrelated jobs (under-decomposition), or two tasks
placed side by side as parallel when one reads what the other writes (false
parallelism).

Solution: A plan checker that needs no model. waves() groups tasks into
topological levels (tasks in one wave can run in parallel), describe() names the
plan's shape (hierarchical, sequential, parallel or mixed) and lint() flags the
anti-patterns: over-decomposition, under-decomposition, false parallelism. The
demo runs it on three plans for an e-bike market brief.

Flow:
  Waves: remaining tasks -> pick tasks whose needs are done -> add them as a wave ↺
  Shape: waves and sub-plans -> name the shape
  Lint:  walk the waves -> flag tiny chains and clashes -> flag tiny or huge tasks
  Demo:  three plans -> print shape, waves and findings

Run: python 1B.02.py (offline, standard library only).
"""

# Standard library only: dataclasses describe a task; permutations pairs up tasks in a wave.
from dataclasses import dataclass, field
from itertools import permutations

# Thresholds for the lint rules.
TINY = 2  # minutes; below this the handoff costs more than the work
HUGE = 60  # minutes; above this one task is hiding a plan
MAX_WRITES = 2  # more outputs than this means several unrelated jobs


# One task in a plan: what it waits for, the data it reads and writes, and its size.
@dataclass
class Task:
    id: str  # a short unique name
    needs: list[str] = field(default_factory=list)  # ids that must finish first
    reads: set[str] = field(default_factory=set)  # data keys it reads
    writes: set[str] = field(default_factory=set)  # data keys it writes
    effort: int = 10  # estimated minutes
    children: list["Task"] = field(default_factory=list)  # HIERARCHICAL: a sub-plan


# Steps 1-3: groups tasks into waves. Tasks in one wave don't need each other, so
# they can run in parallel; each wave needs only the waves before it.
def waves(tasks: list[Task]) -> list[list[Task]]:
    """Topological levels: a task joins the first wave after all its needs."""
    done: set[str] = set()  # ids placed in an earlier wave
    left, out = list(tasks), []  # Step 1: tasks still to place, and the waves so far
    while left:
        # Step 2: every task whose needs are all done joins this wave.
        wave = [t for t in left if set(t.needs) <= done]
        # No task can start: the plan has a cycle or needs a task that doesn't exist.
        if not wave:
            raise ValueError(f"cycle or unknown need among {[t.id for t in left]}")
        out.append(wave)  # Step 3: add them as the next wave
        done |= {t.id for t in wave}
        left = [t for t in left if t.id not in done]  # ↺ repeat with what is left
    return out


# Steps 4-5: names the plan's shape from its waves and sub-plans.
def describe(tasks: list[Task]) -> str:
    levels = waves(tasks)  # Step 4: the waves, plus each task's children below
    shapes = []  # every pattern this plan shows
    # Step 5: each property of the plan points at one decomposition pattern.
    if any(t.children for t in tasks):
        shapes.append("hierarchical")  # a coordinator delegates to a sub-plan
    if len(levels) > 1:
        shapes.append("sequential")  # later waves need earlier outputs
    if any(len(w) > 1 for w in levels):
        shapes.append("parallel")  # independent tasks share a wave
    # One task with no children shows none of the patterns.
    if not shapes:
        return "single task"
    return shapes[0] if len(shapes) == 1 else "mixed: " + " + ".join(shapes)  # or a mix


# Steps 6-8: flags the three anti-patterns, wave by wave and then task by task.
def lint(tasks: list[Task]) -> list[str]:
    findings: list[str] = []  # one message per problem found
    chain: list[str] = []  # the current run of tiny one-task waves
    chained: set[str] = set()  # tasks already reported as part of a chain
    # Step 6: walk the waves in order.
    for wave in waves(tasks) + [[]]:  # the empty wave flushes the last chain
        # Step 7, OVER-DECOMPOSITION: one-task waves in a row are a chain (each needs the
        # one before). Tiny links each pay a handoff for almost no work.
        t = wave[0] if len(wave) == 1 else None
        if t and t.effort < TINY and not t.children:
            chain.append(t.id)  # another tiny link: extend the chain
            continue
        # The chain has ended: three or more tiny links in a row should be merged.
        if len(chain) >= 3:
            findings.append(f"over-decomposition: chain of tiny steps "
                            f"{' -> '.join(chain)}; merge them")
            chained |= set(chain)  # don't report these tasks again one by one
        chain = []  # start looking for a new chain
        # Step 7, FALSE PARALLELISM: same wave, but one task reads what another writes.
        for a, b in permutations(wave, 2):
            if clash := a.reads & b.writes:  # data a reads that b writes
                findings.append(f"false parallelism: {a.id} reads {sorted(clash)}, "
                                f"which {b.id} writes in the same wave")
    # Step 8: check each task on its own.
    for t in tasks:
        # HIERARCHICAL: lint the sub-plan too, and say whose sub-plan it is.
        if t.children:
            findings += [f"inside {t.id}: {f}" for f in lint(t.children)]
            continue
        # A tiny task that wasn't part of a chain still costs a whole handoff.
        if t.effort < TINY and t.id not in chained:
            findings.append(f"over-decomposition: {t.id} is trivially small "
                            f"({t.effort} min); fold it into a neighbour")
        # UNDER-DECOMPOSITION: one task doing several unrelated jobs.
        if len(t.writes) > MAX_WRITES or t.effort > HUGE:
            findings.append(f"under-decomposition: {t.id} writes {len(t.writes)} "
                            f"outputs in ~{t.effort} min; split it")
    return findings  # every problem, in the order found


# Step 9: three demo plans.
# Task(id, needs, reads, writes, effort), for an e-bike market brief.
FAN_OUT = [  # scope, research three topics in parallel, then one writer
    Task("scope", [], set(), {"questions"}, 5),  # wave 1: decide the questions
    Task("pricing", ["scope"], {"questions"}, {"pricing"}, 15),  # wave 2, in parallel
    Task("regulation", ["scope"], {"questions"}, {"rules"}, 15),
    Task("competitors", ["scope"], {"questions"}, {"rivals"}, 20),
    Task("write", ["pricing", "regulation", "competitors"],  # wave 3 needs all three
         {"pricing", "rules", "rivals"}, {"brief"}, 20),
]
CHOPPED = [  # tiny steps, and a "parallel" pair with a hidden data dependency
    Task("open_notes", [], set(), {"raw"}, 1),  # three 1-minute steps in a row
    Task("split_notes", ["open_notes"], {"raw"}, {"chunks"}, 1),
    Task("tag_notes", ["split_notes"], {"chunks"}, {"tags"}, 1),
    Task("find_rivals", ["tag_notes"], {"tags"}, {"rivals"}, 15),  # writes rivals ...
    Task("compare", ["tag_notes"], {"rivals"}, {"table"}, 15),  # ... which compare reads
    Task("write", ["find_rivals", "compare"], {"table"}, {"brief"}, 20),
]
DELEGATED = [  # a coordinator with specialists, one of which does three jobs
    Task("brief", children=[  # HIERARCHICAL: the specialists form a sub-plan
        Task("pricing", [], set(), {"pricing"}, 15),
        Task("regulation", [], set(), {"rules"}, 15),
        Task("everything_else", [], set(), {"rivals", "trends", "brief"}, 90),  # too big
    ]),
]


# Step 10: prints a plan's shape and waves, with each sub-plan under its coordinator.
def show(name: str, tasks: list[Task], indent: str = "") -> None:
    print(f"{indent}{name}: {describe(tasks)}")  # the shape first
    # Then one line per wave, with any sub-plan printed beneath its task.
    for n, wave in enumerate(waves(tasks), 1):
        print(f"{indent}  wave {n}: {', '.join(t.id for t in wave)}")  # tasks run together
        for t in wave:
            if t.children:
                show(t.id, t.children, indent + "    ")  # recurse into the sub-plan


# Run the checker on all three plans: shape and waves, then the lint findings.
if __name__ == "__main__":
    for name, plan in [("FAN_OUT", FAN_OUT), ("CHOPPED", CHOPPED),
                       ("DELEGATED", DELEGATED)]:
        show(name, plan)  # Step 10: shape and waves
        for finding in lint(plan) or ["no findings"]:  # Step 10: the lint findings
            print(f"  lint: {finding}")
        print()
