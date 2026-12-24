"""
Which commands and skills one person can type, from where the files are.

  commands_on(laptop)     every command and skill file, its /name and level
  menu(laptop)            {name: the file that runs}, for a name used twice
  runs(laptop, "review")  what happens when this person types /review

It follows https://code.claude.com/docs/en/skills; it never runs Claude.
  - Left out, as this team has none: commands from the company,
    plugins or an account, and skills in a sub-folder's .claude/.
  - Your own home folder is never opened: the homes are in laptops/.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from checks import config_files

PROJECT = Path(__file__).resolve().parents[1]
# Claude Code has a /review of its own: another name for /code-review.
# Your file with that name comes first.
BUILT_IN = {"review": "code-review", "code-review": "code-review"}


@dataclass(frozen=True)
class Laptop:
    person: str
    home: Path  # stands in for ~; it doesn't have to exist
    project: Path = PROJECT
    left_out: tuple[str, ...] = ()  # .gitignore lines: what they match is not in this person's copy


@dataclass(frozen=True)
class Command:
    name: str  # what you type after the /
    also: str  # a skill can have a second name: the `name` field beside the folder's name
    level: str  # personal or project
    kind: str  # command or skill
    path: str  # as this person sees it: ~/.claude/commands/review.md
    fields: dict
    text: str


def names_of(file: Path, base: Path, fields: dict) -> tuple[str, str]:
    """(name, second name) of a command or skill file."""
    # Step 2: Name each command after its path; register nothing.
    #   Why: Claude Code finds a command by where its file is.
    #   - commands/review.md is /review.
    #   - A folder in between is a prefix: test/missing.md is /test:missing.
    #   - Only a skill can set `name`.
    if file.name == "SKILL.md":
        return file.parent.name, str(fields.get("name") or file.parent.name)
    name = ":".join(file.relative_to(base / "commands").with_suffix("").parts)
    return name, name


def commands_on(laptop: Laptop) -> list[Command]:
    """Every command and skill file this person has, personal ones first."""
    found: list[Command] = []

    def add(level: str, base: Path, shown: str, has) -> None:
        for file in [*sorted((base / "skills").glob("*/SKILL.md")), *sorted((base / "commands").rglob("*.md"))]:
            place = f".claude/{file.relative_to(base).as_posix()}"
            if has(place):
                fields, text = config_files.read(file)
                name, also = names_of(file, base, fields)
                kind = "skill" if file.name == "SKILL.md" else "command"
                found.append(Command(name, also, level, kind, shown + place, fields, text))

    # Step 1: Read the personal level, ~/.claude/ on this person's laptop.
    #   Why: it is outside every repository, so git can't send it to anybody.
    #   - These commands work in all projects this person opens.
    add("personal", laptop.home / ".claude", "~/", lambda place: True)

    # Step 3: Read the project level, .claude/ in this person's clone.
    #   Why: after a git pull everybody has the same files here.
    #   - Except what .gitignore leaves out.
    add("project", laptop.project / ".claude", "", lambda place: not config_files.hidden_by(laptop.left_out, place))
    return found


def menu(laptop: Laptop) -> dict[str, Command]:
    """{name: the file that runs}. One name can be in two places; only one of them runs."""
    found = commands_on(laptop)
    # Step 4: Pick the file that runs: a skill first, then personal first.
    #   Why: one name can be in two places, and only one of them runs.
    #   - So an old copy in ~/.claude/ hides the team's file,
    #     on that laptop only: move a file, don't copy it.
    found.sort(key=lambda one: (one.kind != "skill", one.level != "personal"))
    first: dict[str, Command] = {}
    for one in found:
        first.setdefault(one.name, one)
    for one in found:  # a skill's `name` works too, unless something else has that name already
        first.setdefault(one.also, one)
    return first


def runs(laptop: Laptop, name: str) -> str:
    """What this person gets for /name: a file, Claude Code's own command, or nothing."""
    if mine := menu(laptop).get(name):
        return mine.path
    return f"no file, so Claude Code's own /{BUILT_IN[name]}" if name in BUILT_IN else "unknown command"


def who_starts(command: Command) -> str:
    return "only you" if config_files.is_true(command.fields.get("disable-model-invocation")) else "you or Claude"
