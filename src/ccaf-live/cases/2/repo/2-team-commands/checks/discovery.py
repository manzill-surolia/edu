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


def names_of(file: Path, base: Path, fields: dict) -> tuple[str, str]:
    """(name, second name) of a command or skill file."""
    # Step 2: Verify command is discoverable: its name comes from where its file is, and nothing is registered.
    #
    #   After a git pull Ben can type /review only because .claude/commands/review.md is there: the file's path is the command's name, and test/missing.md becomes /test:missing.
    #
    #   Good practice: add a team command by committing a Markdown file to .claude/commands/: the file's name is the command's name, and nothing needs registering.
    #   Bad practice: renaming a team command's file without telling the team: the command's name changes with it, and the old /name quietly stops working for everyone.
    #
    #   So the check works out every name from the path alone, as Claude Code does: names_of(file, base, fields) returns the name and a skill's second name.
    # A skill is named after its folder, and the name field of its SKILL.md works as a second name.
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

    # Step 1: Read user-scoped commands in ~/.claude/commands/ (personal, machine-only), on this person's laptop.
    #
    #   Dana saved review.md in ~/.claude/commands/, then committed and pushed; but that folder is in her home, outside the repository, so Ben, Ivy and Omar pulled no review.md, and their /review runs Claude Code's own /code-review instead.
    #
    #   Good practice: keep only your personal commands in ~/.claude/commands/; that folder is outside the repository, so git never shares it with the team.
    #   Bad practice: saving a team command in your home folder and pushing: teammates pull nothing, and their /review runs something other than yours.
    #
    #   So the check reads each person's own home first, as Claude Code does, and calls those files personal: commands_on(laptop) starts with laptop.home.
    # add(level, base, shown, has) reads every SKILL.md and command file under ~/.claude/; has lets them all through, as .gitignore has no say there.
    add("personal", laptop.home / ".claude", "~/", lambda place: True)

    # Step 3: Read project-scoped commands in .claude/commands/ (shared, version-controlled), in this person's clone.
    #
    #   Once review.md sits in the repository's .claude/commands/, every git pull brings it, so Ben, Ivy and Omar get the same /review as Dana, read by the same code as before.
    #
    #   Good practice: commit shared commands to the project's .claude/commands/ and keep that folder out of .gitignore, so every git pull gives everyone the same command.
    #   Bad practice: letting .gitignore cover .claude/: the command stays on its author's laptop, and nobody else can type it.
    #
    #   The check reads the project level after the personal one, from the person's copy of the repository: commands_on(laptop) goes on with laptop.project.
    # config_files.hidden_by(laptop.left_out, place) leaves out what .gitignore keeps out of a clone, so a git-ignored command reaches nobody.
    add("project", laptop.project / ".claude", "", lambda place: not config_files.hidden_by(laptop.left_out, place))
    return found


def menu(laptop: Laptop) -> dict[str, Command]:
    """{name: the file that runs}. One name can be in two places; only one of them runs."""
    found = commands_on(laptop)
    # Step 4: Give personal variants different names: when one name is in two places, only one file runs.
    #
    #   If Dana copies review.md into the repository and keeps her old one at home, her laptop still runs her own copy and never the team's; Ivy's /plain-words has a name of its own, so it hides nothing.
    #
    #   Good practice: give your personal version of a team command a name of its own, such as /my-review, so both can run and neither hides the other.
    #   Bad practice: keeping a personal file with the same name as the team's: only one of them runs, and you may never notice the team's version change.
    #
    #   So the check orders the files the way Claude Code chooses between them, and keeps one per name: menu(laptop) returns the file that runs.
    # The sort puts skills before commands and, within each kind, personal files before the project's.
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
