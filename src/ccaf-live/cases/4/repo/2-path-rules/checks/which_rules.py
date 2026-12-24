"""
C4.2 · Test conventions by path: one rule per area, not one CLAUDE.md
Domain 3 · Claude Code Configuration & Workflows (20%)

WHAT THE EXAM TESTS
  - A file in .claude/rules/ with `paths` in its frontmatter loads only
    when Claude works on a file that matches one of its patterns.
  - CLAUDE.md loads in every session, all of it. With three areas in it,
    Claude has to work out which part is for the file it has open.
  - A pattern such as src/hooks/**/*.test.ts follows the kind of file.
    So one rule covers an area whose tests are in several folders.
  - The field is called `paths` and holds glob patterns. A field with
    the name `globs` is ignored: that rule loads in every session.

KEY IDEAS
  - Claude can mix up conventions when it has several sets in front of
    it. Don't ask it to choose better. Load only the set that fits.
  - Distractor: "give each area a clearer heading in CLAUDE.md". Wrong:
    everything still loads, and Claude still picks the section.
  - Distractor: "keep each area in its own file and @import the three".
    Wrong: imports load at the start too. Tidier, but not less.
  - Distractor: "write a CLAUDE.md into each folder that has tests".
    Wrong here: the frontend alone would need three copies, and a new
    folder starts without one.
  - Distractor: "a skill for each area's tests". Wrong: it loads when
    somebody calls it or Claude thinks of it, not every time.

RUN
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


def write_a_new_test(setup: Setup, file: str, create_first: bool) -> tuple[str, list[str]]:
    """Claude writes a test file that doesn't exist yet. Returns the conventions it had in context while it wrote the
    tests, and the rules that arrived too late for that."""
    session = Session(setup)
    # Step 5: A rule arrives with the result of the first tool call on a matching file. For a new file that call is the
    # Write itself, so its text is written without the rule. /generate-test creates the file with one comment line
    # first. That brings the rule in, and the tests are written after it.
    if create_first:
        session.use("Write", file)
    return names(session), session.use("Edit" if create_first else "Write", file)


def main() -> None:
    from demo.work import MODEL_TEST, NEW_TEST, NEXT_MONTH, ONE_PER_AREA, TWO_AREAS
    from explain import explained

    say = explained({
        1: "CLAUDE.md loads at the start of every session, all of it, before Claude has opened a file.",
        2: "Claude has to work out which set is for this file. Two of them say the opposite about mocks.",
        3: "Each area has its own rule. `paths` says which files it is for, in every folder the area has.",
        4: "The path of the file brings its rule in. Nobody has to call it, and Claude doesn't have to choose.",
        5: "A rule arrives after the first tool call on a file. So create the file first, then write the tests.",
        6: "A gap or an overlap in the patterns gives no error. This check compares each path with what the test uses.",
        7: "Count all that is loaded: CLAUDE.md, plus the rule that the test file brings in.",
    })
    before, after = read_setup(PROJECT / "before"), read_setup(PROJECT)
    files = find_tests()
    folders = {file.rpartition("/")[0] for file in files}
    print(f"A gym's old web app: {len(files)} test files in {len(folders)} folders\n")

    print("BEFORE: one CLAUDE.md with all test conventions\n")
    say("[1] sets of conventions when a session starts:")
    for area, text in conventions(Session(before).context).items():
        print(f"      {area:<9}{len(text):>4} characters")
    # Step 2: Open one test file with the old CLAUDE.md. All three sets are in context, and two of them say the opposite
    # about the same thing. For a new test, Claude has little more than the file's path to choose by.
    session = after_opening(before, MODEL_TEST)
    say(f"\n[2] Claude opens {MODEL_TEST}\n      in context: {names(session)}")
    for area in ("api", "database"):
        print(f'      {area} says "{says_about("mock", conventions(session.context)[area])}"')
    counts = sorted({len(conventions(after_opening(before, file).context)) for file in files})
    say(f"[2] sets in context, for each test file: {', '.join(map(str, counts))}")

    print("\nAFTER: one rule per area in .claude/rules/\n")
    for rule in after.rules:
        say(f"[3] {rule.name}")
        for pattern in rule.paths:
            print(f"      {pattern}")
    say(f"\n[4] when a session starts: {names(Session(after))}")
    print("    each test file, opened in a new session:")
    for file in files:
        say(f"[4] {file} -> {names(after_opening(after, file))}")
    print("    one session that goes on to another area:")
    say(f"[4] {', '.join(file.rpartition('/')[2] for file in TWO_AREAS)} -> {names(after_opening(after, *TWO_AREAS))}")

    say("\n[5] a new test file, all tests in the first Write")
    known, late = write_a_new_test(after, NEW_TEST, create_first=False)
    print(f"      in context while writing: {known}\n      too late: {', '.join(late)}")
    say("[5] with /generate-test: one comment line first")
    print(f"      in context while writing: {write_a_new_test(after, NEW_TEST, create_first=True)[0]}")

    wrong = [problem for file, text in files.items() if (problem := file_problem(file, text, after.rules))]
    say(f"\n[6] one rule, and the right one: {len(files) - len(wrong)} of {len(files)} test files")
    for problem in wrong + pattern_problems(files, after.rules):
        print(f"      {problem}")
    print("    tests that somebody may add:")
    for file in NEXT_MONTH:
        found = ", ".join(conventions(after_opening(after, file).context))
        say(f"[6] {file} -> {found or 'NO RULE'}")

    # Step 7: The size is the smaller gain. The old file is loaded whole for every task. The new one is short, and a
    # test file adds the one set it needs.
    say("\n[7] characters in context      before   after")
    for work, opened in {"start of a session": [], **ONE_PER_AREA}.items():
        old, new = (sum(map(len, after_opening(setup, *opened).context.values())) for setup in (before, after))
        print(f"      {work:<24}{old:>7,} {new:>7,}")


if __name__ == "__main__":
    main()
