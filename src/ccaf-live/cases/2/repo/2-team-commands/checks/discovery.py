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
# Claude Code has a /review of its own: an alias of its /code-review skill.
# Here a file of yours named review comes first; the docs don't say so
# outright for an alias, so look in /skills to see that yours loaded.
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


#   Good practice: add a team command by committing a Markdown file to .claude/commands/: the file's name is the command's name, and nothing needs registering.

#   Bad practice: renaming a team command's file without telling the team: the command's name changes with it, and the old /name quietly stops working for everyone.

def names_of(file: Path, base: Path, fields: dict) -> tuple[str, str]:
    """(name, second name) of a command or skill file."""
    # Step 2:

    if file.name == "SKILL.md":
        return file.parent.name, str(fields.get("name") or file.parent.name)
    # A command's path below commands/ is its name, with a colon for each sub-folder in between.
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

    #   Good practice: keep only your personal commands in ~/.claude/commands/; that folder is outside the repository, so git never shares it with the team.

    #   Bad practice: saving a team command in your home folder and pushing: teammates pull nothing, and their /review runs something other than yours.

    # Step 1:

    add("personal", laptop.home / ".claude", "~/", lambda place: True)

    #   Good practice: commit shared commands to the project's .claude/commands/ and keep that folder out of .gitignore, so every git pull gives everyone the same command.

    #   Bad practice: letting .gitignore cover .claude/: the command stays on its author's laptop, and nobody else can type it.

    # Step 3:

    add("project", laptop.project / ".claude", "", lambda place: not config_files.hidden_by(laptop.left_out, place))
    return found


def menu(laptop: Laptop) -> dict[str, Command]:
    """{name: the file that runs}. One name can be in two places; only one of them runs."""
    found = commands_on(laptop)

    #   Good practice: give your personal version of a team command a name of its own, such as /my-review, so both can run and neither hides the other.

    #   Bad practice: keeping a personal file with the same name as the team's: only one of them runs, and you may never notice the team's version change.

    # Step 4:

    found.sort(key=lambda one: (one.kind != "skill", one.level != "personal"))
    first: dict[str, Command] = {}
    # setdefault(one.name, one) keeps the first file for each name, so a later file with the same name never runs.
    for one in found:
        first.setdefault(one.name, one)
    # A skill's second name works too, unless something else has that name already.
    for one in found:
        first.setdefault(one.also, one)
    return first


def runs(laptop: Laptop, name: str) -> str:
    """What this person gets for /name: a file, Claude Code's own command, or nothing."""
    if mine := menu(laptop).get(name):
        return mine.path
    return f"no file, so Claude Code's own /{BUILT_IN[name]}" if name in BUILT_IN else "unknown command"


def who_starts(command: Command) -> str:
    return "only you" if config_files.is_true(command.fields.get("disable-model-invocation")) else "you or Claude"
