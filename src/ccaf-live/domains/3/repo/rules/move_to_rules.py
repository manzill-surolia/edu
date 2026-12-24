"""
Path rules: a file brings its own standards, and no others.

Moves the parts of one long CLAUDE.md into rules, one at a time.
  - After each move it opens every file and checks what loads.

Run:
  python -m rules.move_to_rules   works it out from the files, never
                                  calls Claude
  For the real thing, a list of every rule that loads:
  claude --settings rules/log-loaded-rules.json
"""

from __future__ import annotations

from dataclasses import dataclass
from posixpath import basename

from backend import store
from claude_code.files import is_rule, lines_of
from claude_code.session import Session
from memory.who_gets_what import missing

CLAUDE_MD = ".claude/CLAUDE.md"


@dataclass(frozen=True)
class Check:
    loads_for: list[str]  # the files that bring the rule in
    lack_it: list[str]  # files that the rule is for, and they don't get all of it
    no_use: list[str]  # files that get the rule, and it isn't for them

    @property
    def clean(self) -> bool:
        return bool(self.loads_for) and not self.lack_it and not self.no_use


def check(repo: dict[str, str], rule: str, files: list[str]) -> Check:
    """Opens every file in a new session, and compares what the rule says with what the team agreed on for that file."""
    says = lines_of(rule, repo[rule]) & {s["text"] for s in store.STANDARDS}
    if not says:
        raise ValueError(f"{rule} holds none of the agreed standards, so there is nothing to compare")
    loads_for, lack_it, no_use = [], [], []
    for path in files:
        session = Session(repo)
        session.open_file(path)
        if rule in session.names():
            loads_for.append(path)
            if not says.issubset(store.standards_for(path)):
                no_use.append(path)
        if says.intersection(missing(session, path)):
            lack_it.append(path)
    return Check(loads_for, lack_it, no_use)


def move(repo: dict[str, str], part: str, rule: str, paths: list[str]) -> dict[str, str]:
    """The set-up in which one part of CLAUDE.md is a rule."""
    if not is_rule(rule) or not rule.endswith(".md") or rule in repo:
        raise ValueError(f"{rule} has to be a new .md file in .claude/rules/")
    if repo[CLAUDE_MD].count("\n" + part) != 1:
        raise ValueError(f"{CLAUDE_MD} has to hold the part for {rule} exactly once")
    if not paths or not all(isinstance(p, str) and p.strip() for p in paths):
        raise ValueError(f"{rule} needs paths, or it loads in every session")
    front = "".join(f'  - "{pattern}"\n' for pattern in paths)
    return repo | {CLAUDE_MD: repo[CLAUDE_MD].replace("\n" + part, ""), rule: f"---\npaths:\n{front}---\n{part}"}


def move_and_check(repo: dict[str, str], part: str, rule: str, paths: list[str], files: list[str]) -> tuple[dict, Check]:
    # Step 3: Create .claude/rules/ files with YAML frontmatter path scoping, so rules load only when editing matching files.
    #
    #   Tomas moves the long CLAUDE.md into rules, one part at a time. A wrong pattern is easy to write: src/api/*.py misses the files in src/api/handlers/ and every other folder below src/api/. If he moved all parts at once, nobody would see which pattern left which file without its standards, until somebody's Claude lacked one.
    #
    #   Good practice: move one part of CLAUDE.md into a rule with paths: at a time, then check which files load it, so a wrong pattern shows before Claude misses a standard.
    #   Bad practice: moving every part at once: when a pattern such as src/api/*.py misses subfolders, nobody can tell which rule left which files without their standards.
    #
    #   So each part leaves CLAUDE.md in the same moment it becomes a rule with paths, and then every file of the project is opened in a new session: move_and_check(repo, part, rule, paths, files) keeps the move only when that check is clean.
    # move(repo, part, rule, paths) takes the part out of .claude/CLAUDE.md and writes it as a new rule, with a paths: list in its frontmatter.
    moved = move(repo, part, rule, paths)
    # check(moved, rule, files) opens every file in a new session: which ones bring the rule in, which lack it, which get it for nothing.
    result = check(moved, rule, files)
    # Clean means it loads somewhere, nobody lacks it and nobody gets it without needing it; otherwise the old set-up stays.
    return (moved if result.clean else repo), result


def load_together(repo: dict[str, str], files: list[str]) -> dict[tuple[str, ...], list[str]]:
    """The rules that meet in one file, and in which files. Code can't tell whether two sentences disagree, so somebody has
    to read these side by side."""
    meet: dict[tuple[str, ...], list[str]] = {}
    for path in files:
        session = Session(repo)
        session.open_file(path)
        if len(rules := tuple(filter(is_rule, session.names()))) > 1:
            meet.setdefault(rules, []).append(path)
    return meet


def carries(repo: dict[str, str], path: str) -> tuple[int, int]:
    # Step 7: Path-scoped rules load only when editing matching files: count what a file brings, and what is meant for it.
    #
    #   With one long CLAUDE.md, a session that opens infra/database/main.tf carries 18 of the team's standards, though only 6 of them are for that file. Now a session starts with what every file needs, and the file Claude opens brings its own rules on top, reducing irrelevant context and token usage. A test in the new folder src/gift-cards/ gets its standards on the day it is written.
    #
    #   Good practice: count, for a sample file, how many loaded standards are meant for it, so you can see that path-scoped rules keep Claude's context to what applies.
    #   Bad practice: judging a set-up only by whether the standards load: one long CLAUDE.md gives every file all of them, here 18 for a Terraform file that needs 6.
    #
    #   So the run counts, for each file, the agreed standards that are in context and how many of them are meant for that file: carries(repo, path) returns the two numbers.
    # A new Session(repo) starts with what every file needs; open_file(path) adds what this one file brings.
    session = Session(repo)
    session.open_file(path)
    # store.STANDARDS are the team's standards; the ones in session.lines() are in context now.
    have = {s["text"] for s in store.STANDARDS} & session.lines()
    # store.standards_for(path) are the ones meant for this file; the gap between the two numbers is what the file doesn't need.
    return len(have), len(have.intersection(store.standards_for(path)))


def at_start(repo: dict[str, str]) -> int:
    return len({s["text"] for s in store.STANDARDS} & Session(repo).lines())


def main() -> None:
    from claude_code.files import file_names, in_git, rule_paths, split_frontmatter
    from demo.moving_day import DRAFT, FIRST_TRIES, FORM_TEST, LATER, OPENED, TOPIC, WHO
    from explain import explained
    from rules import old_setup

    say = explained({
        1: "All of it loads at the start. No line says which files it is for.",
        2: "A file per area is tidier. Without paths, or with an import, it still loads at the start.",
        3: "One part at a time leaves CLAUDE.md. Then a session opens every file, to see who gets it.",
        4: "One * stays in a folder, ** crosses folders. A list of folders misses the next one. The check finds both.",
        5: "A copy in CLAUDE.md hides a wrong pattern: every file has the standards anyway.",
        6: "Every rule that matches loads, and none wins. So rules that meet in a file must not disagree.",
        7: "Now the file decides. It brings the standards for its kind, on top of those for every file.",
    })
    now, files = in_git(), file_names() + LATER
    part = {rule: split_frontmatter(now[rule])[1] for rule in FIRST_TRIES}

    def named(paths: list[str]) -> str:
        first = basename(paths[0]) + (" (not there yet)" if paths[0] in LATER else "")
        return first + (f" and {len(paths) - 1} more" if len(paths) > 1 else "")

    print("BEFORE: one CLAUDE.md with a part for every area\n")
    before = old_setup.one_long_file(now)
    print("Claude opens")
    for path in OPENED:
        have, its_own = carries(before, path)
        say(f"[1] {basename(path):<20} {have} standards, {its_own} for it")
    print("\nThree quick repairs, with a file per area")
    for name, repo in old_setup.quick_repairs(now).items():
        say(f"[2] {name:<26} {at_start(repo)} at the start")

    print(f"\nAFTER: {WHO} moves one part at a time\n")
    repo = before
    for rule, tries in FIRST_TRIES.items():
        for paths in [*tries, rule_paths(now[rule])]:
            old = repo
            repo, result = move_and_check(old, part[rule], rule, paths, files)
            say(f"[{3 if result.clean else 4}] {basename(rule)}\n      {', '.join(paths)}")
            if result.clean:
                print(f"      loads for {len(result.loads_for)} files, all right. Start: {at_start(old)} -> {at_start(repo)}")
            if result.lack_it:
                print(f"      lack it: {named(result.lack_it)}")
            if result.no_use:
                print(f"      don't need it: {named(result.no_use)}")

    rule, paths = ".claude/rules/api-handlers.md", ["src/api/*.py"]
    result = check(old_setup.with_a_copy(move(before, part[rule], rule, paths), before), rule, files)
    say(f"\n[5] {basename(rule)}, with a copy in CLAUDE.md\n      {paths[0]}")
    print(f"      lack it: {len(result.lack_it)} files. It loads for: {len(result.loads_for)} files")

    say("\n[6] rules that meet, to read side by side")
    for rules, where in load_together(repo, files).items():
        print("      " + "\n      + ".join(map(basename, rules)) + f"\n        in {named(where)}")
    session = Session(repo | DRAFT)
    session.open_file(FORM_TEST)
    print(f"    a draft: {basename(next(iter(DRAFT)))}\n    {basename(FORM_TEST)} gets both lines:")
    print("\n".join(f"      - {line}" for line in sorted(session.lines()) if TOPIC in line))

    print("\nClaude opens the same files, and a new one")
    for path in [*OPENED, LATER[1]]:
        have, its_own = carries(repo, path)
        say(f"[7] {basename(path):<20} {have} standards, {its_own} for it")


if __name__ == "__main__":
    main()
