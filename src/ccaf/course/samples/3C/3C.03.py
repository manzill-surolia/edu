"""3C.03 · What Skills Are and When to Build Them

Problem: Claude Code has several places to put know-how, and they differ in
when they load and who triggers them. Put a workflow in the wrong one and it
fills every session's context, never loads when it's needed, runs side
effects that Claude shouldn't start on its own, or depends on Claude
remembering something that has to happen every time.

Solution: Decide from a few facts about the workflow. Anything that must
happen every time is a hook; a big reading job whose result fits in a summary
goes to a subagent; a short standing fact goes in CLAUDE.md, or in a path rule
if it applies only to some files. Everything else takes the skill test: is it
frequent enough to repeat, complex enough to need steps or files, and reusable
across sessions or repos? A low score means just ask, and a skill with side
effects becomes a manual skill that only you trigger. This helper scores a few
example workflows and recommends where each belongs.

Flow:
  Each example: next workflow -> recommend() -> print where and why ↺
  Hard rules:   always needed? hook -> big reading? subagent -> one-line fact? CLAUDE.md or rule
  Skill test:   score frequency, steps, reuse -> low score? just ask -> side effects? manual skill -> else a skill

Where know-how can live, by when it loads and who triggers it:
  CLAUDE.md      always loaded. Short facts every session needs
  path rule      .claude/rules/ with paths: loads when matching files are read
  skill          a folder with SKILL.md. Its description is always visible;
                 the body loads only when Claude or you invoke it. Holds
                 procedures, reference docs and scripts
  manual skill   a skill (or command file) with disable-model-invocation:
                 only you run it, for anything with side effects
  subagent       its own context window. For big reading jobs whose result
                 fits in a summary
  hook           runs code on an event, every time. For what must not depend
                 on Claude remembering

Run: python 3C.03.py   (offline, standard library only)
"""

# dataclass turns the annotated fields below into a small record type.
from dataclasses import dataclass


# One workflow, described by the facts that decide where its know-how belongs.
@dataclass
class Workflow:
    name: str                # shown in the report
    per_week: float          # frequency
    steps: int               # complexity: steps or reference pages needed
    reusable: bool           # useful across sessions, people or repos
    side_effects: bool = False   # deploys, writes, sends messages
    must_always: bool = False    # has to happen every time, no exceptions
    big_reading: bool = False    # reads a lot, needs only a summary back
    paths: str = ""              # applies only to these files


# Returns (where it belongs, why). The checks run from the firmest rule to the
# loosest, and the first one that matches wins.
def recommend(w: Workflow) -> tuple[str, str]:
    # Step 4: what must happen every time can't depend on Claude choosing to.
    if w.must_always:
        return "hook", "it must happen every time; a hook doesn't forget"
    # Step 5: a big reading job runs in a subagent's own context window.
    if w.big_reading:
        return "subagent", "it reads a lot; a separate context keeps yours clean"
    # Step 6: a one-step fact used often is a standing fact, not a procedure:
    # a path rule when it's tied to some files, otherwise a line in CLAUDE.md.
    standing_fact = w.steps <= 1 and w.reusable and w.per_week >= 1
    if standing_fact and w.paths:
        return "path rule", f"a short convention that applies only to {w.paths}"
    if standing_fact:  # no paths: every session needs it
        return "CLAUDE.md", "a one-line fact every session needs"
    # Step 7: the skill test. Frequency (capped at 5 a week) and steps (capped
    # at 6) each score 0 to 1, and reuse adds 1, for a score out of 3.
    score = min(w.per_week, 5) / 5 + min(w.steps, 6) / 6 + w.reusable
    # Step 8: too rare or too simple to be worth packaging.
    if score < 1.2:
        return "just ask", f"score {score:.1f}/3: too rare or simple to package"
    # Step 9: worth a skill, but with side effects a person should start it.
    if w.side_effects:
        return "manual skill", (f"score {score:.1f}/3, with side effects: you "
                                "trigger it, not Claude")
    # Step 10: frequent, multi-step and reusable: a skill Claude can load itself.
    return "skill", f"score {score:.1f}/3: frequent, multi-step and reusable"


# Example workflows: name, times per week, steps, reusable, then any flags.
# The trailing comment on each is where recommend() puts it.
EXAMPLES = [
    Workflow("Money is Decimal, never float", 30, 1, True),  # CLAUDE.md
    Workflow("API handlers validate with zod", 10, 1, True, paths="src/api/**"),  # path rule
    Workflow("Write release notes from git log", 1, 5, True),  # skill
    Workflow("Deploy to staging", 4, 6, True, side_effects=True),  # manual skill
    Workflow("Format every edited file", 50, 1, True, must_always=True),  # hook
    Workflow("Find every caller of a legacy API", 2, 4, True, big_reading=True),  # subagent
    Workflow("Rename one variable", 0.2, 1, False),  # just ask
    Workflow("One-off data export for an audit", 0.1, 3, False),  # just ask
]

# Print one row per example: the workflow, where it belongs, and why.
if __name__ == "__main__":
    print(f"{'workflow':<38}{'put it in':<14}why")  # header row
    # Step 1: take each example in turn (↺ until every one is printed).
    for w in EXAMPLES:
        where, why = recommend(w)  # Step 2: the hard rules, then the skill test
        print(f"{w.name:<38}{where:<14}{why}")  # Step 3: where it goes, and why
