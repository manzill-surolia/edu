"""
D3.1 · Team standards go in git, so a new developer's Claude gets them
Domain 3 · Claude Code Configuration & Workflows (20%)

WHAT THE EXAM TESTS
  - Three levels. User: ~/.claude/CLAUDE.md, one person, all projects.
    Project: CLAUDE.md or .claude/CLAUDE.md, in git, everybody. Folder:
    a CLAUDE.md that loads when Claude works with a file in there.
  - The levels add up. None replaces another, so two lines that disagree
    leave Claude to pick one.
  - Two ways to split a long file. @path imports a page and loads with
    the file that names it. A rule in .claude/rules/ covers one topic,
    and with paths: it waits for a matching file.
  - Claude knows the standards for one developer and not for another?
    Compare what loaded. The exam's answer is /memory. Today
    `/context all` lists what loaded at the start; /memory also lists
    places that have no file yet.

KEY IDEAS
  - Ask two questions about a standard: who needs it, and for which
    files? The answers name its place.
  - Distractor: "put a line in the shared CLAUDE.md that imports the
    file from ~/.claude/". Wrong: ~ is a different folder on every
    laptop, and a new one has no such file.
  - Distractor: "give each folder with tests its own CLAUDE.md". Wrong:
    the text is copied from folder to folder, and the next new folder
    has none.
  - Distractor: "cut the long CLAUDE.md into imports to save context".
    Wrong: an import loads at the start too. A rule with paths waits.

RUN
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


def start(who: str, repo: dict, homes: dict) -> Session:
    """One developer starts Claude Code: the laptop has the clone of the repository, and that person's home folder."""
    hook = store.record(who)
    return Session(repo | homes.get(who, {}), on_load=hook)


def missing(session: Session, path: str) -> list[str]:
    # Step 8: Compare what the team agreed on for this file with the lines that are in context. Whoever has them all
    # can't see the gap, so the check has to run for the newest developer too. In context doesn't mean obeyed: what
    # must never happen needs a deny rule or a hook.
    have = session.lines()
    return [text for text in store.standards_for(path) if text not in have]


def audit(people: list[str], paths: list[str], repo: dict, homes: dict) -> dict[tuple[str, str], int]:
    """How many of a file's standards each person's Claude has after opening it, every time in a new session."""
    found = {}
    for path in paths:
        for who in people:
            session = start(who, repo, homes)
            session.open_file(path)
            found[path, who] = len(store.standards_for(path)) - len(missing(session, path))
    return found


def onboarding_gaps(page: str, session: Session) -> list[str]:
    # Step 9: The onboarding page says what a new developer's session should load. Code goes through the page with a
    # session, so the page can't promise a file that doesn't load, or keep quiet about one that does.
    seen = {"at the start": (set(re.findall(r"^- `([^`]+)`$", page, re.M)), set(session.names()))}
    for path, brings in re.findall(r"^\| `([^`]+)` \| (.+) \|$", page, re.M):
        seen[path] = set(re.findall(r"`([^`]+)`", brings)), {e["file_path"] for e in session.open_file(path)}
    return [f"{when}: {name} {'does not load' if name in promised else 'is not on the page'}"
            for when, (promised, loaded) in seen.items() for name in sorted(promised ^ loaded)]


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
