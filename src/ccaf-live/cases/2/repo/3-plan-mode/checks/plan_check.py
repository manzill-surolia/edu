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


# We define check_plan(): it returns the findings for a plan, as a list of texts; an empty list means approve it.
def check_plan(plan: object, shop: dict[str, str]) -> list[str]:
    # shape_problems(plan) lists what is wrong with the plan's shape; if anything is (`:=` keeps the list in found), we return that and check no further.
    if found := shape_problems(plan):
        return found

    # We keep the plan's phases in phases; the shape is good, so found is an empty list that the checks below add to.
    phases = plan["phases"]

    #   Good practice: ask the model for its plan in a fixed shape, phases with their files and tests, so you can check it for missing files before you approve it.

    #   Bad practice: approving a plan after a quick read: a forgotten file or a phase in the wrong order looks fine in prose and shows up only once the code breaks.

    # Step 4:

    # affected(shop) gives every file Express touches, with its kind: tests, set-up, route files or shared handlers.
    kinds = affected(shop)

    # We collect two sets: every name the phases list under "files", and every name they list under "tests" (each pair of braces is a short for loop that builds a set).
    in_files, in_tests = ({name for phase in phases for name in phase[key]} for key in ("files", "tests"))

    # A name the phases list that is not a file of the shop is a finding; we show the first three, joined with commas.
    if unknown := [name for name in sorted(in_files | in_tests) if name not in shop]:
        found.append(f"no such file: {', '.join(unknown[:3])}")

    # A file listed under "tests" that affected() doesn't call a test is a finding.
    if wrong := [name for name in sorted(in_tests) if name in shop and kinds.get(name) != "tests"]:
        found.append(f"named as a test, but is none: {short(wrong)}")

    # A file that no phase moves (a test missing from in_tests, any other file missing from in_files) is a finding.
    if forgotten := [name for name, kind in kinds.items() if name not in (in_tests if kind == "tests" else in_files)]:
        found.append(f"in no phase: {short(forgotten)}")

    # We go through the phases from last to first (reversed), so each file keeps the first phase that changes it; app.js can change in many phases, so it is left out.
    moves = {name: n for n, phase in reversed(list(enumerate(phases, 1))) for name in phase["files"] if name != APP}

    # We start an empty dict, late: for each shared part, the phases that need it before it moves.
    late: dict[str, list[int]] = {}

    # We go through every file the plan moves, with the number of its phase (n).
    for name, n in moves.items():
        # needs(shop, name) lists the shared parts that file can't work without.
        for part in needs(shop, name):
            # If the part moves in a later phase than n (a part no phase moves counts as 0), we note phase n under that part with setdefault and append.
            if moves.get(part, 0) > n:
                late.setdefault(part, []).append(n)

    # Each late part is a finding, with its own phase and the earliest phase that needs it (min(users)).
    found += [f"{short([part])} moves in phase {moves[part]}, but phase {min(users)} needs it"
              for part, users in late.items()]

    # A plan of one phase is a finding: no test runs before everything has changed.
    if len(phases) == 1:
        found.append("one phase only: no test runs before everything has changed")

    # We define in_phases(): it returns the numbers of the phases for which is_wrong(phase) is True, joined with commas ("" when there are none).
    def in_phases(is_wrong) -> str:
        # enumerate(phases, 1) numbers the phases from 1, and ", ".join puts the numbers of the wrong ones in one text.
        return ", ".join(str(n) for n, phase in enumerate(phases, 1) if is_wrong(phase))

    # A phase that moves a route file (is_route_file) but not app.js, which uses the routes, is a finding.
    if some := in_phases(lambda p: any(map(is_route_file, p["files"])) and APP not in p["files"]):
        found.append(f"phase {some}: moves routes, but not app.js, which uses them")

    # A phase with an empty list of files is a finding.
    if some := in_phases(lambda p: not p["files"]):
        found.append(f"phase {some}: changes no file")

    # A phase with an empty list of tests is a finding: nothing shows that it worked.
    if some := in_phases(lambda p: not p["tests"]):
        found.append(f"phase {some}: no test shows that it worked")

    # A phase that leaves out a test of a file it changes (tests_of(shop, f) minus the phase's tests is not empty) is a finding.
    if some := in_phases(lambda p: p["tests"] and any(set(tests_of(shop, f)) - set(p["tests"]) for f in p["files"])):
        found.append(f"phase {some}: leaves out tests of a file it changes")

    # A phase that lists a .test.js file among the files it changes is a finding: it changes the tests that judge it.
    if some := in_phases(lambda p: any(name.endswith(".test.js") for name in p["files"])):
        found.append(f"phase {some}: changes the tests that judge it")

    # We return every finding.
    return found
