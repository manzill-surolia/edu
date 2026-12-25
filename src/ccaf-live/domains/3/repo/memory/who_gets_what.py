"""
Team standards go in git, so a new developer's Claude gets them.

Shows who has which standard in context, before and after the move.
  - Before: standards sit in home folders and scattered CLAUDE.md files.
  - After: CLAUDE.md, imports and rules, all in git.

Run:
  python -m memory.who_gets_what   works it out from the files, never
                                   calls Claude
  For the real thing: start claude in this folder, type /context all
"""

from __future__ import annotations

import re
from collections import Counter
from posixpath import basename

from backend import store
from claude_code.files import home_of, in_git
from claude_code.session import Session

# Names for the types below, from the inside out.
# One file and who opened it: ("src/database/orders.py", "sam")
FileAndPerson = tuple[str, str]

# Each such pair -> how many of the file's standards were in context.
StandardCounts = dict[FileAndPerson, int]


def start(who: str, repo: dict, homes: dict) -> Session:
    """One developer starts Claude Code: the laptop has the clone of the repository, and that person's home folder."""
    hook = store.record(who)
    return Session(repo | homes.get(who, {}), on_load=hook)


#   Good practice: check first that the person's session has a standard in context (/context lists the memory files loaded) when the model ignores it: unseen text can't be followed.

#   Bad practice: testing the set-up only on the laptop of the person who wrote it: that person has every file, so a newcomer's missing standards stay invisible.

# missing(): the standards for a file that a session lacks.
#   def missing(...)  makes a function with this name
#   session: Session  input: one person's session, with its files loaded
#   path: str         input: the file, "src/database/orders.py"
#   -> list[str]      returns the texts of the standards not in context
def missing(session: Session, path: str) -> list[str]:
    # Step 8:

    # session.lines() gives every line of instructions in this session's context, as a set, in `have`.
    have = session.lines()

    # store.standards_for(path) gives what the team agreed on for this file, a list of texts, in `agreed`.
    agreed = store.standards_for(path)

    # We start an empty list for the standards that this session lacks.
    lacking = []

    # We go through the agreed standards one by one, in their order (a for loop).
    for text in agreed:
        # If no line in context says this standard (`not in have`), we add it to the end of `lacking` with .append().
        if text not in have:
            lacking.append(text)

    # We return the standards not in context; an empty list means the session has them all.
    return lacking


def audit(people: list[str], paths: list[str], repo: dict, homes: dict) -> StandardCounts:
    """How many of a file's standards each person's Claude has after opening it, every time in a new session."""
    found = {}
    for path in paths:
        for who in people:
            session = start(who, repo, homes)
            session.open_file(path)
            found[path, who] = len(store.standards_for(path)) - len(missing(session, path))
    return found


#   Good practice: check the onboarding page's list of memory files against a new developer's fresh session, so the page can't promise files that don't load.

#   Bad practice: writing the list once and trusting it: add a rule next month and the page goes stale, and a newcomer believes the model has instructions it lacks.

# onboarding_gaps(): where the onboarding page and a session differ.
#   def onboarding_gaps(...)  makes a function with this name
#   page: str                 input: the text of docs/onboarding.md
#   session: Session          input: a new developer's fresh session
#   -> list[str]              returns one line of text for each difference
def onboarding_gaps(page: str, session: Session) -> list[str]:
    # Step 9:

    # For the start we keep two sets: the page's list, and what loaded.
    #   {"at the start": (A, B)}     a dict: this key leads to two sets
    #   re.findall(..., page, re.M)  finds each line like "- `CLAUDE.md`"
    #   ([^`]+)                      the part it keeps: the name between ` `
    #   set(...)                     the names as a set: each one once
    #   session.names()              the files that the session loaded
    seen = {"at the start": (set(re.findall(r"^- `([^`]+)`$", page, re.M)), set(session.names()))}

    # We go through the page's table rows: a file, and what it brings.
    #   re.findall(...)          a pair for each row like "| `file` | ... |"
    #   for path, brings in ...  takes each pair apart into two names
    #   path                     the file to open: "src/database/orders.py"
    #   brings                   the rest of the row: the names it promises
    for path, brings in re.findall(r"^\| `([^`]+)` \| (.+) \|$", page, re.M):
        # For that file: the names the row promises, and what really loads.
        #   seen[path] = A, B              keeps two sets under this file
        #   re.findall(..., brings)        every name between ` ` in the row
        #   session.open_file(path)        opens it: the events this adds
        #   {e["file_path"] for e in ...}  a set of those events' paths
        seen[path] = set(re.findall(r"`([^`]+)`", brings)), {e["file_path"] for e in session.open_file(path)}

    # We start an empty list for the gaps.
    gaps = []

    # We go through each moment with its two sets: promised and loaded.
    #   seen.items()        pairs: a moment, and its two sets
    #   when                the moment: "at the start", or a file's path
    #   (promised, loaded)  takes the two sets apart into two names
    for when, (promised, loaded) in seen.items():
        # We go through the names that only one of the two sets has.
        #   promised ^ loaded  a new set: the names in one set only
        #   sorted(...)        puts them in order, a to z
        for name in sorted(promised ^ loaded):
            # If the page promised this name (`in promised`), it is in one set only because it never loaded, so we set `problem` to "does not load".
            if name in promised:
                problem = "does not load"
            else:
                # If not, the name only loaded: the page never lists it, so we set `problem` to "is not on the page".
                problem = "is not on the page"

            # We add one line for this name to the end of gaps: when, which file, what is wrong (an f-string fills in the values).
            gaps.append(f"{when}: {name} {problem}")

    # We return the list of gaps; an empty list means the page and the session agree.
    return gaps


def main() -> None:
    from demo.first_day import A_TEST, NEW, OPENED, SENIOR
    from explain import explained
    from memory import old_setup

    say = explained({
        1: "A home folder's CLAUDE.md loads first, for its owner only. Git never sees it, so nobody else has it.",
        2: "The project level is in git, so it comes with the clone. A new laptop starts with this and nothing else.",
        3: "A folder's CLAUDE.md waits for a file in its own folder. Another folder gets nothing from it.",
        4: "This line is in git, but ~ is a different folder on every laptop. It finds the file for one person only.",
        5: "What holds for every file goes into the project's CLAUDE.md. An import loads with it, at the start.",
        6: "A rule with paths follows one kind of file into every folder, and waits until one is opened.",
        7: "Only this folder needs the page on migrations, so only this folder's CLAUDE.md imports it.",
        8: "Compare what the team agreed on with what is in context, for every developer. That finds a gap.",
        9: "A checklist gets old. Code goes through it with a new developer's session and compares.",
    })
    name = {who: d["name"] for who, d in store.DEVELOPERS.items()}

    def brings_in(events: list[dict]) -> str:
        return "".join(f"\n      + {e['file_path']}" for e in events) or "\n      + nothing"

    print("BEFORE: each standard is where somebody wrote it down\n")
    before = old_setup.REPO, old_setup.HOMES
    sessions = {who: start(who, *before) for who in (SENIOR, NEW)}
    for who, session in sessions.items():
        print(f"{name[who]} starts claude")
        for event in session.loaded:
            say(f"[{1 if event['memory_type'] == 'User' else 2}] {event['memory_type']:<9}{event['file_path']}")
        session.open_file(A_TEST)
    print(f"both open {A_TEST}\n{name[NEW]}'s Claude doesn't have these, {name[SENIOR]}'s does:")
    known = sessions[SENIOR].lines()
    print("\n".join(f"      - {text}" for text in missing(sessions[NEW], A_TEST) if text in known))

    print(f"\n{name[NEW]} goes on in the API")
    for path in OPENED[2:4]:
        say(f"[3] {path}{brings_in(sessions[NEW].open_file(path))}")

    print(f"\n{'standards in context':<36}{name[SENIOR]:>7}{name[NEW]:>6}")
    counts = audit([SENIOR, NEW], OPENED, *before)
    for path in OPENED:
        of = len(store.standards_for(path))
        print(f"{path:<36}{f'{counts[path, SENIOR]} of {of}':>7}{f'{counts[path, NEW]} of {of}':>8}")

    print("\nA first repair: the shared CLAUDE.md gets an import")
    say("[4] @~/.claude/react-testing.md")
    for who in (SENIOR, NEW):
        session = start(who, *old_setup.with_import_from_home())
        print(f"      {name[who]}: {'no such file on this laptop' if session.not_there else 'it loads'}")

    print("\nAFTER: each standard is where everybody gets it\n")
    now = in_git(), {who: home_of(who) for who in store.DEVELOPERS}
    session = start(NEW, *now)
    print(f"{name[NEW]} starts claude")
    for event in session.loaded:
        say(f"[5] {'  import' if event['load_reason'] == 'include' else event['memory_type']:<9}{event['file_path']}")
    print("and opens")
    next_line = "\n" + " " * 26 + "+ "
    for path in OPENED:
        new = session.open_file(path)
        rules = [e["file_path"] for e in new if e["load_reason"] == "path_glob_match"]
        say(f"[6] {basename(path):<21} + {next_line.join(map(basename, rules)) or 'nothing new'}")
        if folder := [e["file_path"] for e in new if e["file_path"] not in rules]:
            say(f"[7] {basename(path):<21} + {next_line.join(folder)}")

    store.reset()
    counts = audit(list(name), OPENED, *now)
    print()
    for path in OPENED:  # every time a new session
        of = len(store.standards_for(path))
        say(f"[8] {basename(path):<21} all {of}, for {sum(counts[path, who] == of for who in name)} of {len(name)} people")
    print(f"      loaded in these {len(counts)} sessions:")
    times = Counter(event["file_path"] for event in store.LOADED)
    for file in (".claude/CLAUDE.md", ".claude/rules/react-testing.md", "src/database/CLAUDE.md"):
        print(f"      {times[file]:>3} times  {file}")

    gaps = onboarding_gaps(now[0]["docs/onboarding.md"], start(NEW, *now))
    say(f"\n[9] docs/onboarding.md {'; '.join(gaps) or 'matches what loads'}")


if __name__ == "__main__":
    main()
