"""
D3.3 · Path rules: a file brings its own standards, and no others
Domain 3 · Claude Code Configuration & Workflows (20%)

WHAT THE EXAM TESTS
  - A file in .claude/rules/ with `paths:` in its frontmatter loads when
    Claude works on a matching file. Without `paths:` it loads at the
    start of every session, like CLAUDE.md.
  - * stays inside one folder, ** crosses folders. **/*.test.tsx finds
    every test. src/api/*.py finds nothing in src/api/handlers/.
  - One kind of file in many folders: a rule. What belongs to one
    folder: a CLAUDE.md in that folder.
  - Several rules can match one file. All of them load.

KEY IDEAS
  - Move one part at a time out of a long CLAUDE.md, and check it before
    the next one. If a file lacks something, you know which pattern is
    wrong.
  - Distractor: "a file per topic already saves context". Wrong: it is
    easier to look after, but without paths it loads every time.
  - Distractor: "import the rules in CLAUDE.md, so that Claude finds
    them". Wrong: Claude Code finds them alone, and an import loads
    them at the start.
  - Distractor: "keep the old text until all rules work". Wrong: with a
    copy in CLAUDE.md you can't see that a rule never loads.
  - Distractor: "the rule with the narrower pattern wins". Wrong: both
    are in context, and Claude may follow either.

RUN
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
    # Step 3: One part moves at a time. It leaves CLAUDE.md in the same moment, and then every file is opened. If a file
    # gets too little or too much, the old set-up stays: the part is still in CLAUDE.md, and nobody lacks anything.
    moved = move(repo, part, rule, paths)
    result = check(moved, rule, files)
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
    # Step 7: Count the standards in context when Claude works on this file, and those that are for it. With rules, the
    # two numbers are close: a session starts with what every file needs, and the file that Claude opens brings the rest.
    session = Session(repo)
    session.open_file(path)
    have = {s["text"] for s in store.STANDARDS} & session.lines()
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
