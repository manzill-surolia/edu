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

# What write_a_new_test() gives back: the conventions in context while the model wrote, and the names of the rules that came too late.
WritingContext = tuple[str, list[str]]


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


# write_a_new_test(): the model writes a test file that doesn't exist yet; it returns what was in context while it wrote, and the rules that came too late.
#   def write_a_new_test(...)  makes a function with this name; main()
#                              and the tests call it
#   setup: Setup               input: the new setup, one rule per area
#   file: str                  input: the new test file,
#                              "src/components/Card.test.tsx"
#   create_first: bool         input: True when the first Write only
#                              creates the file, as /generate-test does
#   -> WritingContext          returns two results: ("no test
#                              conventions", ["testing-frontend.md"])
def write_a_new_test(setup: Setup, file: str, create_first: bool) -> WritingContext:
    # We start a new session with this setup (Session): only CLAUDE.md and the rules without paths are in context.
    session = Session(setup)

    #   Good practice: Get a path rule into context before the model writes what it governs: have your slash command create the file first, then fill it, so the rule arrives in time.

    #   Bad practice: Writing a new test file in one go (create_first=False here): its rule arrives with that Write, after the tests are already written.

    # Step 5:

    # If create_first is True, the first call is a Write that only creates the file, so session.use() brings its path rule in before the tests are written.
    if create_first:
        session.use("Write", file)

    # names(session) is what the model had in context while it wrote the tests, and we keep it in known.
    known = names(session)

    # If the file was created first, the tests go in with an Edit, so tool is "Edit".
    if create_first:
        tool = "Edit"
    else:
        # If not, the tests go in with the Write that creates the file, so tool is "Write".
        tool = "Write"

    # session.use() for the tests' own call returns the rules that came with it: too late, as the tests are already written.
    late = session.use(tool, file)

    # We return both results: what was in context, and the rules that came too late.
    return known, late


# main(): shows step by step which test conventions each setup loads, for which file, and how many characters each puts in context.
#   def main()  makes a function with this name; `python -m
#               checks.which_rules` runs it
#   -> None     returns nothing: it prints the run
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

    # We read the old setup in before/ with read_setup(): one CLAUDE.md with all conventions (`/` joins a folder and a name into one path).
    before = read_setup(PROJECT / "before")

    # We read the new setup in this folder with read_setup(): one rule per area.
    after = read_setup(PROJECT)

    # We read every test file below src/ with find_tests(), as a dict {path: text}.
    files = find_tests()

    # We collect the folders of the test files (the braces make a set, so each folder counts once).
    #   file.rpartition("/")     splits the path at its last /
    #   [0]                      the part before it: "src/models"
    #   {... for file in files}  a set of them, one for each test file
    folders = {file.rpartition("/")[0] for file in files}

    # We print how many test files there are, and in how many folders.
    print(f"A gym's old web app: {len(files)} test files in {len(folders)} folders\n")

    # We print the heading of the old setup.
    print("BEFORE: one CLAUDE.md with all test conventions\n")

    # We print the first line of step 1, which gets its note above it.
    say("[1] sets of conventions when a session starts:")

    # We start a new session of the old setup with Session(before), before any file is read.
    old_start = Session(before)

    # conventions() finds the sets of test conventions in its context by their headings: {area: text}.
    old_sets = conventions(old_start.context)

    # For each set, we print its area and its length in characters.
    #   .items()        each area with its text: ("api", "- Mock ...")
    #   {area:<9}       the area, left-aligned in 9 places
    #   {len(text):>4}  its length, right-aligned in 4 places: " 469"
    for area, text in old_sets.items():
        print(f"      {area:<9}{len(text):>4} characters")

    #   Good practice: Load only the conventions that apply to the file at hand, so the model never has to choose between rule sets that contradict each other.

    #   Bad practice: With "Mock the models" and "Never mock a model" both in context, the model has to guess from the file name which one applies, and can guess wrong.

    # Step 2:

    # With after_opening(), we start a new session of the old setup in which the model reads MODEL_TEST, a test of a database model.
    session = after_opening(before, MODEL_TEST)

    # names(session) lists the areas whose test conventions are in session.context (all three), and we print them under step 2.
    say(f"\n[2] Claude opens {MODEL_TEST}\n      in context: {names(session)}")

    # We go through the API set and the database set, the two that disagree about mocks.
    for area in ("api", "database"):
        # conventions() finds the sets in the session's context: {area: text}.
        sets_in_context = conventions(session.context)

        # says_about("mock", ...) quotes the first sentence of this area's set that is about mocks: "Mock the models."
        about_mocks = says_about("mock", sets_in_context[area])

        # We print the area and its sentence.
        print(f'      {area} says "{about_mocks}"')

    # We start an empty set for the counts: a set keeps each count once.
    different_counts = set()

    # The same for every test file: we count the sets in context after opening it with the old setup.
    for file in files:
        # With after_opening(), we start a new session of the old setup in which the model reads this file.
        old_session = after_opening(before, file)

        # conventions() finds the sets of test conventions in that session's context.
        old_session_sets = conventions(old_session.context)

        # We add their number to the set of counts.
        different_counts.add(len(old_session_sets))

    # sorted() puts the counts in order, as a list.
    counts = sorted(different_counts)

    # We join the counts with commas: with the old setup it is "3", for every file.
    #   map(str, counts)  turns each number into text: "3"
    #   ", ".join(...)    one text, with ", " between them
    counts_as_text = ", ".join(map(str, counts))

    # We print the counts under step 2.
    say(f"[2] sets in context, for each test file: {counts_as_text}")

    # We print the heading of the new setup.
    print("\nAFTER: one rule per area in .claude/rules/\n")

    # We go through every rule of the new setup.
    for rule in after.rules:
        # We print the rule's name under step 3.
        say(f"[3] {rule.name}")

        # Below it we print each of its paths patterns, one per line.
        for pattern in rule.paths:
            print(f"      {pattern}")

    # We start a new session of the new setup with Session(after), before any file is read.
    new_start = Session(after)

    # We print its test conventions: none, because CLAUDE.md holds none and every rule has paths.
    say(f"\n[4] when a session starts: {names(new_start)}")

    # We print the heading for the test files, each in a new session.
    print("    each test file, opened in a new session:")

    # We go through every test file.
    for file in files:
        # With after_opening(), we start a new session of the new setup in which the model reads this file.
        new_session = after_opening(after, file)

        # We print the file and the areas whose conventions came in with it.
        say(f"[4] {file} -> {names(new_session)}")

    # We print the heading for one session that reads files of two areas.
    print("    one session that goes on to another area:")

    # We start an empty list for the file names of TWO_AREAS, without their folders.
    short_names = []

    # We go through the two files in TWO_AREAS.
    for file in TWO_AREAS:
        # We add the part of the path after its last slash: "Button.test.tsx" (rpartition("/") splits at the last /, [2] is what follows it).
        short_names.append(file.rpartition("/")[2])

    # We join the names with commas: "Button.test.tsx, User.test.js".
    names_as_text = ", ".join(short_names)

    # One session reads both files in TWO_AREAS, one after the other (`*` lays the list out item by item).
    both_session = after_opening(after, *TWO_AREAS)

    # We print the names and the areas in context: both areas, as each file brought its own rule in.
    say(f"[4] {names_as_text} -> {names(both_session)}")

    # We print the heading of step 5: a new test file, with all its tests in the first Write.
    say("\n[5] a new test file, all tests in the first Write")

    # write_a_new_test() lets the model write NEW_TEST in one Write (create_first=False), and gives back two results.
    #   known, late = ...  fills two names from the two results
    #   known              what it had in context: "no test conventions"
    #   late               the rules that came after: testing-frontend.md
    known, late = write_a_new_test(after, NEW_TEST, create_first=False)

    # We print both: the conventions in context while writing, and the rules that came too late (`\n` starts a new line).
    print(f"      in context while writing: {known}\n      too late: {', '.join(late)}")

    # We print the second way: /generate-test creates the file first, with one comment line.
    say("[5] with /generate-test: one comment line first")

    # We write NEW_TEST again with create_first=True: /generate-test creates the file first.
    with_create_first = write_a_new_test(after, NEW_TEST, create_first=True)

    # We print what was in context while writing ([0] takes the first of the two results): "frontend".
    print(f"      in context while writing: {with_create_first[0]}")

    # We start an empty list for the problems of the test files.
    wrong = []

    # We go through every test file with its text (files.items()).
    for file, text in files.items():
        # file_problem() says what is wrong with the rules of this file, or gives "" when it gets the one rule of its area.
        problem = file_problem(file, text, after.rules)

        # If there is a problem (the text is not empty), we keep it in wrong.
        if problem:
            wrong.append(problem)

    # We print how many test files get exactly one rule, and the right one.
    say(f"\n[6] one rule, and the right one: {len(files) - len(wrong)} of {len(files)} test files")

    # We print every problem: those of the test files, then those pattern_problems() finds in the patterns (a rule with no paths, a pattern that matches no test file); `+` joins the two lists.
    for problem in wrong + pattern_problems(files, after.rules):
        print(f"      {problem}")

    # We print the heading for tests that may be added later.
    print("    tests that somebody may add:")

    # We go through NEXT_MONTH, two test files that somebody may add next month.
    for file in NEXT_MONTH:
        # With after_opening(), we start a new session of the new setup in which the model reads the file.
        later_session = after_opening(after, file)

        # We join the areas whose conventions came in, with commas; none gives "".
        found = ", ".join(conventions(later_session.context))

        # We print the areas, or NO RULE when nothing came in (`or` takes the second text when the first is empty).
        say(f"[6] {file} -> {found or 'NO RULE'}")

    #   Good practice: Measure what each setup puts in the model's context: every loaded line costs tokens in each request and is one more instruction the model may misapply.

    #   Bad practice: Keeping every area's rules in CLAUDE.md pays for them in every session, even one that touches no test at all.

    # Step 7:

    # We print the heading of step 7: the characters in context, before and after.
    say("\n[7] characters in context      before   after")

    # We go through the start of a session (no file opened) and one test file per area from ONE_PER_AREA.
    #   {"start of a session": [], ...}  a new dict: no file for the start
    #   **ONE_PER_AREA                   adds that dict's items to it
    #   for work, opened in ...          the kind of work, the files opened
    for work, opened in {"start of a session": [], **ONE_PER_AREA}.items():
        # We start an empty list for the two totals: the old setup's, then the new one's.
        totals = []

        # We go through both setups: old, then new.
        for setup in (before, after):
            # With after_opening(), we start a new session of this setup in which the model reads those files (`*` lays the list out item by item).
            loaded = after_opening(setup, *opened)

            # We take the texts in its context (context.values()).
            texts = loaded.context.values()

            # We add up their lengths in characters (map(len, ...) gives the length of each text, sum() adds them up).
            total = sum(map(len, texts))

            # We add the total to totals.
            totals.append(total)

        # We keep the first total, the old setup's, in old.
        old = totals[0]

        # We keep the second total, the new setup's, in new.
        new = totals[1]

        # We print the kind of work, left-aligned in 24 places (`:<24`), and both counts, right-aligned in 7 places with a comma every three digits (`:>7,`).
        print(f"      {work:<24}{old:>7,} {new:>7,}")


if __name__ == "__main__":
    main()
