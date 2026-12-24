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

# We define names_of(): it returns two names for a command or skill file (-> tuple[str, str]): its name and its second name.
def names_of(file: Path, base: Path, fields: dict) -> tuple[str, str]:
    # Step 2:

    # A skill (a file named SKILL.md) is named after its folder (file.parent.name); its `name` field, if it has one, is the second name.
    if file.name == "SKILL.md":
        return file.parent.name, str(fields.get("name") or file.parent.name)

    # A command's path below commands/, without .md (with_suffix("")), is its name, with a colon (":".join) for each sub-folder in between.
    name = ":".join(file.relative_to(base / "commands").with_suffix("").parts)

    # A command has no second name, so we return its name twice.
    return name, name


# We define commands_on(): it returns every command and skill file this person has, as a list of Command, personal ones first.
def commands_on(laptop: Laptop) -> list[Command]:
    # We start with an empty list, found, that add() fills.
    found: list[Command] = []

    # We define add(): it appends every skill and command file below one .claude folder (base) that this person has (has(place) is True).
    def add(level: str, base: Path, shown: str, has) -> None:
        # We go through every skills/<name>/SKILL.md, then every .md file anywhere below commands/ (rglob), each list sorted (`*` lays a list out item by item).
        for file in [*sorted((base / "skills").glob("*/SKILL.md")), *sorted((base / "commands").rglob("*.md"))]:
            # We write the file's place as it is inside .claude/, e.g. ".claude/commands/review.md" (as_posix() uses / between folders).
            place = f".claude/{file.relative_to(base).as_posix()}"

            # If this person has the file (the has function says True), we read it and add it.
            if has(place):
                # config_files.read(file) splits the file into its fields (between the --- lines) and the text below them.
                fields, text = config_files.read(file)

                # names_of() gives the name you type after the / and the second name.
                name, also = names_of(file, base, fields)

                # A file named SKILL.md is a skill; any other .md file is a command (`if ... else`).
                kind = "skill" if file.name == "SKILL.md" else "command"

                # We append one Command; its path is shown + place, e.g. "~/" + ".claude/commands/review.md" for a personal file.
                found.append(Command(name, also, level, kind, shown + place, fields, text))

    #   Good practice: keep only your personal commands in ~/.claude/commands/; that folder is outside the repository, so git never shares it with the team.

    #   Bad practice: saving a team command in your home folder and pushing: teammates pull nothing, and their /review runs something other than yours.

    # Step 1:

    # add() reads the person's own ~/.claude/ (laptop.home) first, as "personal"; every file there counts (the lambda always answers True).
    add("personal", laptop.home / ".claude", "~/", lambda place: True)

    #   Good practice: commit shared commands to the project's .claude/commands/ and keep that folder out of .gitignore, so every git pull gives everyone the same command.

    #   Bad practice: letting .gitignore cover .claude/: the command stays on its author's laptop, and nobody else can type it.

    # Step 3:

    # Then add() reads the project's .claude/, as "project"; a file counts only if config_files.hidden_by() says .gitignore (laptop.left_out) doesn't leave it out.
    add("project", laptop.project / ".claude", "", lambda place: not config_files.hidden_by(laptop.left_out, place))

    # We return every file found, personal ones first.
    return found


# We define menu(): it returns a dict {name: the file that runs}; one name can be in two places, and only one of them runs.
def menu(laptop: Laptop) -> dict[str, Command]:
    # commands_on(laptop) gives every command and skill file this person has.
    found = commands_on(laptop)

    #   Good practice: give your personal version of a team command a name of its own, such as /my-review, so both can run and neither hides the other.

    #   Bad practice: keeping a personal file with the same name as the team's: only one of them runs, and you may never notice the team's version change.

    # Step 4:

    # We sort skills before commands, and within each, personal files before project ones (False sorts before True in the key).
    found.sort(key=lambda one: (one.kind != "skill", one.level != "personal"))

    # We start an empty dict, first, for the file that runs under each name.
    first: dict[str, Command] = {}

    # setdefault(one.name, one) keeps the first file for each name, so a later file with the same name never runs.
    for one in found:
        first.setdefault(one.name, one)

    # A skill's second name (one.also) works too, unless something else has that name already; setdefault leaves a name that is taken alone.
    for one in found:
        first.setdefault(one.also, one)

    # We return the names with the file that runs for each.
    return first


def runs(laptop: Laptop, name: str) -> str:
    """What this person gets for /name: a file, Claude Code's own command, or nothing."""
    if mine := menu(laptop).get(name):
        return mine.path
    return f"no file, so Claude Code's own /{BUILT_IN[name]}" if name in BUILT_IN else "unknown command"


def who_starts(command: Command) -> str:
    return "only you" if config_files.is_true(command.fields.get("disable-model-invocation")) else "you or Claude"
