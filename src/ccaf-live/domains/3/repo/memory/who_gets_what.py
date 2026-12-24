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


def start(who: str, repo: dict, homes: dict) -> Session:
    """One developer starts Claude Code: the laptop has the clone of the repository, and that person's home folder."""
    hook = store.record(who)
    return Session(repo | homes.get(who, {}), on_load=hook)


def missing(session: Session, path: str) -> list[str]:
    # Step 8: Diagnose configuration hierarchy issues: compare a file's agreed standards with the lines in context.
    #
    #   In the old set-up Nadia and Sam both open src/components/BuyButton.test.tsx, and only Nadia's Claude has the React test standards: they are in her ~/.claude/CLAUDE.md. Sam is a new team member not receiving instructions, and nothing warns him; Nadia, who has them all, can't see the gap. Being in context is not being obeyed, either: CLAUDE.md is for a preference, settings permission rules for a prohibition (.claude/settings.json denies Read(./.env)), and a hook for an action that must run every time; those two are enforced configuration.
    #
    #   Good practice: check first that the person's session has a standard in context (/context lists the memory files loaded) when Claude ignores it: unseen text can't be followed.
    #   Bad practice: testing the set-up only on the laptop of the person who wrote it: that person has every file, so a newcomer's missing standards stay invisible.
    #
    #   So code compares, for one person and one file, what the team agreed on with every line that person's session has in context: missing(session, path) returns the standards that aren't there.
    # session.lines() is every line of instructions in context, without its list mark.
    have = session.lines()
    # store.standards_for(path) is what the team agreed on for this file; each one that isn't in `have` is missing.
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
    # Step 9: Verify which memory files are loaded against the onboarding checklist, with a new developer's session.
    #
    #   docs/onboarding.md tells Sam which files his Claude loads at the start, and which ones each kind of file brings. A checklist like that gets old: add a rule next month, and the page still promises the old list, until somebody's session behaves differently from what it says.
    #
    #   Good practice: check the onboarding page's list of memory files against a new developer's fresh session, so the page can't promise files that don't load.
    #   Bad practice: writing the list once and trusting it: add a rule next month and the page goes stale, and a newcomer believes Claude has instructions it lacks.
    #
    #   So code reads the page and compares it with what a new session really loads, both ways: onboarding_gaps(page, session) returns each file the page promises that doesn't load, and each one that loads but isn't on the page.
    # The page's list lines (- `CLAUDE.md`) are what it promises at the start; session.names() is what really loaded.
    seen = {"at the start": (set(re.findall(r"^- `([^`]+)`$", page, re.M)), set(session.names()))}
    # Each table row names a file and what it brings; session.open_file(path) shows what really comes with it.
    for path, brings in re.findall(r"^\| `([^`]+)` \| (.+) \|$", page, re.M):
        seen[path] = set(re.findall(r"`([^`]+)`", brings)), {e["file_path"] for e in session.open_file(path)}
    # promised ^ loaded keeps the names on one side only: promised but not loaded, or loaded but not on the page.
    gaps = []
    for when, (promised, loaded) in seen.items():
        for name in sorted(promised ^ loaded):
            gaps.append(f"{when}: {name} {'does not load' if name in promised else 'is not on the page'}")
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
