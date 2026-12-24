"""
Test conventions by path: one rule per area, not one CLAUDE.md.

It loads the old and the new setup the way Claude Code does.
  - Then it shows which conventions each test file gets.
  - And how much each setup puts in context.

Run:
  python -m checks.which_rules   reads this project's own files, never
                                 calls Claude
"""

from __future__ import annotations

from checks.coverage import file_problem, find_tests, pattern_problems
from checks.rule_loader import PROJECT, Session, Setup, conventions, read_setup


def names(session: Session) -> str:
    """The areas whose test conventions are in the session's context."""
    return ", ".join(conventions(session.context)) or "no test conventions"


def after_opening(setup: Setup, *files: str) -> Session:
    """A new session in which Claude reads these files."""
    session = Session(setup)
    for file in files:
        session.use("Read", file)
    return session


def says_about(word: str, text: str) -> str:
    """The first sentence with this word in a set of conventions, or "" when there is none."""
    return next((line[2:].split(". ")[0].rstrip(".") + "." for line in text.splitlines()
                 if line.startswith("- ") and word in line.lower()), "")


# We define write_a_new_test(): the model writes a test file that doesn't exist yet; it returns what was in context while it wrote, and the rules that came too late (-> tuple).
def write_a_new_test(setup: Setup, file: str, create_first: bool) -> tuple[str, list[str]]:
    # We start a new session with this setup (Session): only CLAUDE.md and the rules without paths are in context.
    session = Session(setup)

    #   Good practice: Get a path rule into context before the model writes what it governs: have your slash command create the file first, then fill it, so the rule arrives in time.

    #   Bad practice: Writing a new test file in one go (create_first=False here): its rule arrives with that Write, after the tests are already written.

    # Step 5:

    # If create_first is True, the first call is a Write that only creates the file, so session.use() brings its path rule in before the tests are written.
    if create_first:
        session.use("Write", file)

    # names(session) is what the model had while it wrote the tests; session.use() for the tests' own call (Edit, or Write in one go) returns the rules that came too late.
    return names(session), session.use("Edit" if create_first else "Write", file)


# We define main(): it shows step by step which test conventions each setup loads, for which file, and how many characters each puts in context.
def main() -> None:
    # We import the files the run pretends the model works on, from demo/work.py.
    from demo.work import MODEL_TEST, NEW_TEST, NEXT_MONTH, ONE_PER_AREA, TWO_AREAS

    # We import explained(), which makes a print() that explains the run as it goes.
    from explain import explained

    # say prints like print(), and puts the note of step n above the first line that starts with [n]; the dict holds one note per step.
    say = explained({
        1: "CLAUDE.md loads at the start of every session, all of it, before Claude has opened a file.",
        2: "Claude has to work out which set is for this file. Two of them say the opposite about mocks.",
        3: "Each area has its own rule. `paths` says which files it is for, in every folder the area has.",
        4: "The path of the file brings its rule in. Nobody has to call it, and Claude doesn't have to choose.",
        5: "A rule arrives after the first tool call on a file. So create the file first, then write the tests.",
        6: "A gap or an overlap in the patterns gives no error. This check compares each path with what the test uses.",
        7: "Count all that is loaded: CLAUDE.md, plus the rule that the test file brings in.",
    })

    # We read both setups with read_setup(): the old one in before/ (one CLAUDE.md with all conventions) and the new one in this folder (one rule per area).
    before, after = read_setup(PROJECT / "before"), read_setup(PROJECT)

    # We read every test file below src/ with find_tests(), as a dict {path: text}.
    files = find_tests()

    # We collect the folders of the test files: rpartition("/")[0] keeps the part of each path before its last slash (the braces make a set, so each folder counts once).
    folders = {file.rpartition("/")[0] for file in files}

    # We print how many test files there are, and in how many folders.
    print(f"A gym's old web app: {len(files)} test files in {len(folders)} folders\n")

    # We print the heading of the old setup.
    print("BEFORE: one CLAUDE.md with all test conventions\n")

    # We print the first line of step 1, which gets its note above it.
    say("[1] sets of conventions when a session starts:")

    # For each set in a new session of the old setup (conventions() finds them by their headings), we print its area and its length in characters.
    for area, text in conventions(Session(before).context).items():
        print(f"      {area:<9}{len(text):>4} characters")

    #   Good practice: Load only the conventions that apply to the file at hand, so the model never has to choose between rule sets that contradict each other.

    #   Bad practice: With "Mock the models" and "Never mock a model" both in context, the model has to guess from the file name which one applies, and can guess wrong.

    # Step 2:

    # With after_opening(), we start a new session of the old setup in which the model reads MODEL_TEST, a test of a database model.
    session = after_opening(before, MODEL_TEST)

    # names(session) lists the areas whose test conventions are in session.context (all three), and we print them under step 2.
    say(f"\n[2] Claude opens {MODEL_TEST}\n      in context: {names(session)}")

    # says_about("mock", text) quotes what the API set and the database set say about mocks, and we print both.
    for area in ("api", "database"):
        print(f'      {area} says "{says_about("mock", conventions(session.context)[area])}"')

    # The same for every test file: we count the sets in context after opening it with the old setup (the braces keep each count once, sorted puts them in order).
    counts = sorted({len(conventions(after_opening(before, file).context)) for file in files})

    # We print the counts, joined with commas (map(str, ...) turns each number into text): with the old setup it is 3 for every file.
    say(f"[2] sets in context, for each test file: {', '.join(map(str, counts))}")

    # We print the heading of the new setup.
    print("\nAFTER: one rule per area in .claude/rules/\n")

    # We go through every rule of the new setup.
    for rule in after.rules:
        # We print the rule's name under step 3.
        say(f"[3] {rule.name}")

        # Below it we print each of its paths patterns, one per line.
        for pattern in rule.paths:
            print(f"      {pattern}")

    # We print the test conventions of a new session of the new setup, before any file is read: none, because CLAUDE.md holds none and every rule has paths.
    say(f"\n[4] when a session starts: {names(Session(after))}")

    # We print the heading for the test files, each in a new session.
    print("    each test file, opened in a new session:")

    # For each test file, we start a new session of the new setup that reads it, and print the areas whose conventions came in.
    for file in files:
        say(f"[4] {file} -> {names(after_opening(after, file))}")

    # We print the heading for one session that reads files of two areas.
    print("    one session that goes on to another area:")

    # One session reads both files in TWO_AREAS (`*` lays the list out item by item); we print their names (the part after the last slash) and the areas in context.
    say(f"[4] {', '.join(file.rpartition('/')[2] for file in TWO_AREAS)} -> {names(after_opening(after, *TWO_AREAS))}")

    # We print the heading of step 5: a new test file, with all its tests in the first Write.
    say("\n[5] a new test file, all tests in the first Write")

    # write_a_new_test() lets the model write NEW_TEST in one Write (create_first=False): known is what it had in context, late the rules that came after.
    known, late = write_a_new_test(after, NEW_TEST, create_first=False)

    # We print both: the conventions in context while writing, and the rules that came too late.
    print(f"      in context while writing: {known}\n      too late: {', '.join(late)}")

    # We print the second way: /generate-test creates the file first, with one comment line.
    say("[5] with /generate-test: one comment line first")

    # We write NEW_TEST again with create_first=True and print what was in context while writing ([0] takes the first of the two results).
    print(f"      in context while writing: {write_a_new_test(after, NEW_TEST, create_first=True)[0]}")

    # We keep the problem of every test file for which file_problem() finds one (`:=` stores the result in problem while it is tested).
    wrong = [problem for file, text in files.items() if (problem := file_problem(file, text, after.rules))]

    # We print how many test files get exactly one rule, and the right one.
    say(f"\n[6] one rule, and the right one: {len(files) - len(wrong)} of {len(files)} test files")

    # We print every problem: those of the test files, then those pattern_problems() finds in the patterns (a rule with no paths, a pattern that matches no test file).
    for problem in wrong + pattern_problems(files, after.rules):
        print(f"      {problem}")

    # We print the heading for tests that may be added later.
    print("    tests that somebody may add:")

    # We go through NEXT_MONTH, two test files that somebody may add next month.
    for file in NEXT_MONTH:
        # We start a new session of the new setup that reads the file, and join the areas whose conventions came in.
        found = ", ".join(conventions(after_opening(after, file).context))

        # We print the areas, or NO RULE when nothing came in (`or` takes the second text when the first is empty).
        say(f"[6] {file} -> {found or 'NO RULE'}")

    #   Good practice: Measure what each setup puts in the model's context: every loaded line costs tokens in each request and is one more instruction the model may misapply.

    #   Bad practice: Keeping every area's rules in CLAUDE.md pays for them in every session, even one that touches no test at all.

    # Step 7:

    # We print the heading of step 7: the characters in context, before and after.
    say("\n[7] characters in context      before   after")

    # We go through the start of a session (no file opened) and one test file per area from ONE_PER_AREA (`**` puts that dict's items into this one).
    for work, opened in {"start of a session": [], **ONE_PER_AREA}.items():
        # We add up the lengths of all the texts in context after opening those files (sum(map(len, ...))), once for each setup: old, then new.
        old, new = (sum(map(len, after_opening(setup, *opened).context.values())) for setup in (before, after))

        # We print the kind of work, left-aligned in 24 places (`:<24`), and both counts, right-aligned in 7 places with a comma every three digits (`:>7,`).
        print(f"      {work:<24}{old:>7,} {new:>7,}")


if __name__ == "__main__":
    main()
