"""
Reads a plan as data and finds its holes, before anything changes.

  check_plan(plan, shop)  findings; an empty list means approve it
  in_short(plan)          the plan in one line
  tests_of(shop, file)    the tests of one file (users.js -> users.test.js)

A person decides the approach. What can be counted, code counts:
  - no file is forgotten,
  - the order works,
  - every phase has its tests.
"""

from __future__ import annotations

from checks.contract import APP, is_route_file
from choose.survey import affected, needs


def tests_of(shop: dict[str, str], file: str) -> list[str]:
    stem = file.removesuffix(".js")
    return [name for name in (f"{stem}.test.js", f"{stem}.errors.test.js") if name in shop]


def shape_problems(plan: object) -> list[str]:
    """A plan can come in any shape. Nothing below may crash on it."""
    def texts(value: object) -> bool:
        return isinstance(value, list) and all(isinstance(x, str) for x in value)

    if not isinstance(plan, dict) or not isinstance(plan.get("phases"), list) or not plan["phases"]:
        return ["the plan has no phases"]
    found = [] if plan.get("approach") in ("wrap", "replace") else ["the plan doesn't choose between wrap and replace"]
    if not isinstance(plan.get("why"), str) or not plan["why"].strip():
        found.append("the plan gives no reason for its approach")
    for n, phase in enumerate(plan["phases"], 1):
        if not isinstance(phase, dict) or not isinstance(phase.get("name"), str) or not texts(phase.get("files")) or not texts(phase.get("tests")):
            found.append(f"phase {n} needs a name, a list of files and a list of tests")
    return found


def in_short(plan: object) -> str:
    """replace Express, 5 phases of 3 + 6 + 5 + 2 + 30 files"""
    if shape_problems(plan):
        return "a plan that can't be read"
    sizes = " + ".join(str(len({*phase["files"], *phase["tests"]})) for phase in plan["phases"])
    return f"{plan['approach']} Express, {count(len(plan['phases']), 'phase')} of {sizes} files"


def short(names: list[str]) -> str:
    """auth.js, users.js, app.js and 5 more"""
    names = [name.split("/")[-1] for name in names]
    return ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else "")


def count(n: int, what: str) -> str:
    return f"{n} {what}" if n == 1 else f"{n} {what}s"


def check_plan(plan: object, shop: dict[str, str]) -> list[str]:
    if found := shape_problems(plan):
        return found
    phases = plan["phases"]
    # Step 4: When the design proposal emerges, check it like code before it becomes code.
    #
    #   Claude's plan comes as data, phases with their files and tests, so code can see what a quick read misses: a file in no phase, or a shared handler that moves after the routes that need it.
    #
    #   Good practice: ask Claude for its plan in a fixed shape, phases with their files and tests, so you can check it for missing files before you approve it.
    #   Bad practice: approving a plan after a quick read: a forgotten file or a phase in the wrong order looks fine in prose and shows up only once the code breaks.
    #
    #   A person still decides the approach; what can be counted, code counts: check_plan(plan, shop) returns the findings, and an empty list means it found no hole.
    # affected(shop) gives every file tied to Express, to compare with the files and tests that the phases name.
    kinds = affected(shop)
    in_files, in_tests = ({name for phase in phases for name in phase[key]} for key in ("files", "tests"))
    # A name that is not in the shop, a "test" that is none, and a file that no phase moves are each a finding.
    if unknown := [name for name in sorted(in_files | in_tests) if name not in shop]:
        found.append(f"no such file: {', '.join(unknown[:3])}")
    if wrong := [name for name in sorted(in_tests) if name in shop and kinds.get(name) != "tests"]:
        found.append(f"named as a test, but is none: {short(wrong)}")
    if forgotten := [name for name, kind in kinds.items() if name not in (in_tests if kind == "tests" else in_files)]:
        found.append(f"in no phase: {short(forgotten)}")

    # The phase in which a file moves is the first one that changes it. app.js brings everything together, so it changes
    # again in every phase and is left out here.
    moves = {name: n for n, phase in reversed(list(enumerate(phases, 1))) for name in phase["files"] if name != APP}
    late: dict[str, list[int]] = {}  # shared part: the phases that need it too early
    for name, n in moves.items():
        for part in needs(shop, name):
            if moves.get(part, 0) > n:
                late.setdefault(part, []).append(n)
    found += [f"{short([part])} moves in phase {moves[part]}, but phase {min(users)} needs it"
              for part, users in late.items()]

    if len(phases) == 1:
        found.append("one phase only: no test runs before everything has changed")

    def in_phases(is_wrong) -> str:
        return ", ".join(str(n) for n, phase in enumerate(phases, 1) if is_wrong(phase))

    if some := in_phases(lambda p: any(map(is_route_file, p["files"])) and APP not in p["files"]):
        found.append(f"phase {some}: moves routes, but not app.js, which uses them")
    if some := in_phases(lambda p: not p["files"]):
        found.append(f"phase {some}: changes no file")
    if some := in_phases(lambda p: not p["tests"]):
        found.append(f"phase {some}: no test shows that it worked")
    if some := in_phases(lambda p: p["tests"] and any(set(tests_of(shop, f)) - set(p["tests"]) for f in p["files"])):
        found.append(f"phase {some}: leaves out tests of a file it changes")
    if some := in_phases(lambda p: any(name.endswith(".test.js") for name in p["files"])):
        found.append(f"phase {some}: changes the tests that judge it")
    return found
