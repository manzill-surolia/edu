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


def write_a_new_test(setup: Setup, file: str, create_first: bool) -> tuple[str, list[str]]:
    """Claude writes a test file that doesn't exist yet. Returns the conventions it had in context while it wrote the
    tests, and the rules that arrived too late for that."""
    session = Session(setup)
    # Step 5: Make /generate-test create the test file first, so it uses loaded rules when it writes the tests.
    #
    #   A rule arrives with the result of the first tool call on its file. For a test file that doesn't exist yet, such as src/components/Card.test.tsx, that first call is the Write that holds all the tests, so they are written before testing-frontend.md is there.
    #
    #   Good practice: Get a path rule into context before Claude writes what it governs: have your slash command create the file first, then fill it, so the rule arrives in time.
    #   Bad practice: Writing a new test file in one go (create_first=False here): its rule arrives with that Write, after the tests are already written.
    #
    #   So /generate-test first creates the file with one comment line, which brings the rule in, and then writes the tests: write_a_new_test(setup, file, create_first) plays both ways.
    # With create_first, a Write with only a comment line comes first: session.use("Write", file) brings the rule in.
    # The memory docs say a Write on a matching file loads its rule, without singling out a new file;
    # a Read of the file right after creating it is a safe extra step.
    if create_first:
        session.use("Write", file)
    # names(session) is what Claude had while it wrote the tests; session.use() for the tests' own call returns the rules that came too late.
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
    # Step 2: Show why it sometimes applies the wrong convention set: open one test file with the old CLAUDE.md.
    #
    #   With the old file, all three sets are already in front of Claude when it opens src/models/User.test.js, a database test. Claude must infer whether it's frontend/API/DB from little more than the path, and the sets disagree: the API set says "Mock the models", the database set "Never mock a model".
    #
    #   Good practice: Load only the conventions that apply to the file at hand, so Claude never has to choose between rule sets that contradict each other.
    #   Bad practice: With "Mock the models" and "Never mock a model" both in context, Claude has to guess from the file name which one applies, and can guess wrong.
    #
    #   The code opens that one file in a new session with the old setup and lists the sets then in context: after_opening(before, MODEL_TEST) does it.
    # after_opening(setup, *files) starts a Session and reads each file with session.use("Read", file).
    session = after_opening(before, MODEL_TEST)
    # names(session) lists the areas whose test conventions are in session.context: all three.
    say(f"\n[2] Claude opens {MODEL_TEST}\n      in context: {names(session)}")
    # says_about("mock", text) quotes what the API and the database sets say about mocks.
    for area in ("api", "database"):
        print(f'      {area} says "{says_about("mock", conventions(session.context)[area])}"')
    # The same for every test file: with the old setup, each one has all three sets in context.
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

    # Step 7: Count what CLAUDE.md saves with its removed test conventions, reducing irrelevant context and token usage.
    #
    #   The old CLAUDE.md came whole into every session, so even a task that touches no test carried all three sets. The new one is short, and a test file adds only the one set it needs. Less in context is the smaller gain: the bigger one is that Claude gets the right set.
    #
    #   Good practice: Measure what each setup puts in Claude's context: every loaded line costs tokens in each request and is one more instruction Claude may misapply.
    #   Bad practice: Keeping every area's rules in CLAUDE.md pays for them in every session, even one that touches no test at all.
    #
    #   Code counts the characters of every instruction file in context, with the old setup and the new: after_opening(setup, *opened) loads them for each piece of work.
    # One row per piece of work: the start of a session, then one test file of each area from ONE_PER_AREA.
    say("\n[7] characters in context      before   after")
    for work, opened in {"start of a session": [], **ONE_PER_AREA}.items():
        # The lengths of all the texts in after_opening(setup, *opened).context add up to what each setup puts in context.
        old, new = (sum(map(len, after_opening(setup, *opened).context.values())) for setup in (before, after))
        print(f"      {work:<24}{old:>7,} {new:>7,}")


if __name__ == "__main__":
    main()
