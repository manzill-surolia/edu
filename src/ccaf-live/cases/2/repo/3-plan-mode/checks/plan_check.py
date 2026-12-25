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

# The numbers of the phases that need a shared part: [1, 2].
PhaseNumbers = list[int]

# Each shared part -> the phases that need it before it moves.
NeededBy = dict[str, PhaseNumbers]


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


# check_plan(): finds the holes in a plan before anything changes; an empty list means approve it.
#   def check_plan(...)   makes a function with this name; Review in
#                         session/migrate.py runs it on every plan
#   plan: object          input: the model's plan as it came, e.g.
#                         {"approach": "replace", "phases": [...]}
#   shop: dict[str, str]  input: each file's path -> its text
#   -> list[str]          returns the findings, "in no phase:
#                         package.json"; [] means approve it
def check_plan(plan: object, shop: dict[str, str]) -> list[str]:
    # shape_problems(plan) lists what is wrong with the plan's shape: no phases, no approach, a phase without files.
    found = shape_problems(plan)

    # If the shape is wrong, we return that and check no further: the checks below would crash on a plan of the wrong shape.
    if found:
        return found

    # We keep the plan's phases in phases; the shape is good, so found is an empty list that the checks below add to.
    phases = plan["phases"]

    #   Good practice: ask the model for its plan in a fixed shape, phases with their files and tests, so you can check it for missing files before you approve it.

    #   Bad practice: approving a plan after a quick read: a forgotten file or a phase in the wrong order looks fine in prose and shows up only once the code breaks.

    # Step 4:

    # affected(shop) gives every file Express touches, with its kind: tests, set-up, route files or shared handlers.
    kinds = affected(shop)

    # We start an empty set for every name the phases list under "files" (a set holds each name once).
    in_files = set()

    # We go through the phases.
    for phase in phases:
        # We go through the names this phase lists under "files".
        for name in phase["files"]:
            # We add the name to in_files.
            in_files.add(name)

    # We start an empty set for every name the phases list under "tests".
    in_tests = set()

    # We go through the phases again.
    for phase in phases:
        # We go through the names this phase lists under "tests".
        for name in phase["tests"]:
            # We add the name to in_tests.
            in_tests.add(name)

    # We join the two sets (`|`): every name the plan lists anywhere.
    listed = in_files | in_tests

    # We start an empty list for the names that are no file of the shop.
    unknown = []

    # We go through the listed names in name order, with sorted().
    for name in sorted(listed):
        # A name that is not a file of the shop is one the model made up or misspelled.
        if name not in shop:
            # We add it to unknown.
            unknown.append(name)

    # If any name is unknown, that is a finding.
    if unknown:
        # We join the first three names with commas (unknown[:3] keeps at most three).
        first_three = ", ".join(unknown[:3])

        # We add the finding.
        found.append(f"no such file: {first_three}")

    # We start an empty list for the files listed as tests that are none.
    wrong = []

    # We go through the names under "tests" in name order.
    for name in sorted(in_tests):
        # A file of the shop that affected() doesn't call a test is listed in the wrong place.
        if name in shop and kinds.get(name) != "tests":
            # We add it to wrong.
            wrong.append(name)

    # If any file is listed as a test wrongly, that is a finding; short() names the first three.
    if wrong:
        found.append(f"named as a test, but is none: {short(wrong)}")

    # We start an empty list for the files that no phase moves.
    forgotten = []

    # We go through every file Express touches, with its kind.
    for name, kind in kinds.items():
        # A test must be under "tests".
        if kind == "tests":
            # We look for it in in_tests.
            listed_in = in_tests
        else:
            # Any other file must be under "files", so we look for it in in_files.
            listed_in = in_files

        # The mistake we catch: a file no phase moves; the first plan forgets package.json.
        if name not in listed_in:
            # We add it to forgotten.
            forgotten.append(name)

    # If any file is forgotten, that is a finding; short() names the first three.
    if forgotten:
        found.append(f"in no phase: {short(forgotten)}")

    # We number the phases from 1, with enumerate(), and keep the pairs (1, phase), (2, phase), ... in a list.
    numbered_phases = list(enumerate(phases, 1))

    # We start an empty dict, moves: each file -> the number of the first phase that changes it.
    moves = {}

    # We go through the phases from last to first (reversed), so an earlier phase writes over a later one and each file keeps the first.
    for n, phase in reversed(numbered_phases):
        # We go through the files this phase changes.
        for name in phase["files"]:
            # app.js changes in many phases, so it has no one phase, and we leave it out.
            if name != APP:
                # We note the phase number under the file's name.
                moves[name] = n

    # We start an empty dict, late: for each shared part, the phases that need it before it moves.
    late: NeededBy = {}

    # We go through every file the plan moves, with the number of its phase (n).
    for name, n in moves.items():
        # needs(shop, name) lists the shared parts that file can't work without.
        for part in needs(shop, name):
            # If the part moves in a later phase than n (a part no phase moves counts as 0), we note phase n under that part.
            #   moves.get(part, 0)         the part's phase, or 0
            #   late.setdefault(part, [])  the part's list, made if new
            #   .append(n)                 adds phase n to that list
            if moves.get(part, 0) > n:
                late.setdefault(part, []).append(n)

    # Each late part is a finding, with its own phase and the earliest phase that needs it (the brackets are a short for loop).
    #   for part, users in late.items()  each part and the phases needing it
    #   short([part])                    its file name: "error-handler.js"
    #   moves[part]                      the phase it moves in: 4
    #   min(users)                       the earliest phase needing it: 1
    found += [f"{short([part])} moves in phase {moves[part]}, but phase {min(users)} needs it"
              for part, users in late.items()]

    # A plan of one phase is a finding: no test runs before everything has changed.
    if len(phases) == 1:
        found.append("one phase only: no test runs before everything has changed")

    # in_phases(): the numbers of the phases a test finds wrong, joined with commas.
    #   def in_phases(...)  makes a function inside check_plan(); the checks
    #                       below run it, each with its own test
    #   is_wrong            input: a test that gets one phase and says True
    #                       when the phase is wrong
    #   -> str              returns the numbers, "1, 2"; "" when none is
    def in_phases(is_wrong) -> str:
        # We start an empty list for the numbers of the wrong phases.
        numbers = []

        # We go through the phases, numbered from 1 with enumerate().
        for n, phase in enumerate(phases, 1):
            # If is_wrong(phase) is True, we add the phase's number, as text (str), to numbers.
            if is_wrong(phase):
                numbers.append(str(n))

        # ", ".join puts the numbers in one text: "1, 2".
        return ", ".join(numbers)

    # We list the phases that move a route file (is_route_file) but not app.js, which uses the routes.
    #   lambda p: ...                 a small test that gets one phase
    #   any(map(is_route_file, ...))  True if a file is a route file
    #   APP not in p["files"]         and app.js is not among them
    without_app = in_phases(lambda p: any(map(is_route_file, p["files"])) and APP not in p["files"])

    # If any phase does, that is a finding: app.js would still bring in routes that have moved.
    if without_app:
        found.append(f"phase {without_app}: moves routes, but not app.js, which uses them")

    # We list the phases with an empty list of files.
    no_files = in_phases(lambda p: not p["files"])

    # If any, that is a finding: such a phase changes nothing.
    if no_files:
        found.append(f"phase {no_files}: changes no file")

    # We list the phases with an empty list of tests.
    no_tests = in_phases(lambda p: not p["tests"])

    # If any, that is a finding: nothing shows that the phase worked.
    if no_tests:
        found.append(f"phase {no_tests}: no test shows that it worked")

    # We list the phases that leave out a test of a file they change.
    #   p["tests"] and ...     only for a phase that has tests at all
    #   tests_of(shop, f)      the tests of file f: users.test.js, ...
    #   set(...) - set(...)    those missing from the phase's tests
    #   any(... for f in ...)  True if any file of the phase misses one
    left_out = in_phases(lambda p: p["tests"] and any(set(tests_of(shop, f)) - set(p["tests"]) for f in p["files"]))

    # If any, that is a finding.
    if left_out:
        found.append(f"phase {left_out}: leaves out tests of a file it changes")

    # We list the phases that list a .test.js file among the files they change.
    #   any(... for name in p["files"])  True if one of its files
    #   name.endswith(".test.js")        is a test file
    changes_tests = in_phases(lambda p: any(name.endswith(".test.js") for name in p["files"]))

    # If any, that is a finding: such a phase changes the tests that judge it.
    if changes_tests:
        found.append(f"phase {changes_tests}: changes the tests that judge it")

    # We return every finding.
    return found
