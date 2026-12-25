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

# names_of(): the two names of a command or skill file: the name you type after the /, and its second name.
#   def names_of(...)   makes a function with this name; add() in
#                       commands_on() runs it for each file
#   file: Path          input: the file, ".../commands/review.md"
#   base: Path          input: the .claude folder it is in
#   fields: dict        input: the file's fields, {"name": ...}
#   -> tuple[str, str]  returns the two names: ("review", "review")
def names_of(file: Path, base: Path, fields: dict) -> tuple[str, str]:
    # Step 2:

    # If the file is named SKILL.md, it is a skill, and we return its two names here.
    if file.name == "SKILL.md":
        # A skill is named after its folder; its `name` field, if it has one, is the second name.
        #   file.parent.name         the folder's name: "analyze-codebase"
        #   fields.get("name")       the `name` field, or None
        #   ... or file.parent.name  the folder's name if it is empty
        #   str(...)                 the second name as text
        return file.parent.name, str(fields.get("name") or file.parent.name)

    # We work out the commands folder inside this .claude folder (the / operator joins paths).
    commands_folder = base / "commands"

    # relative_to() gives the file's path below commands/, such as "test/missing.md".
    below_commands = file.relative_to(commands_folder)

    # with_suffix("") takes the .md off the end: "test/missing".
    without_md = below_commands.with_suffix("")

    # The command's name is that path with a colon (":".join) between its parts (.parts): "test:missing".
    name = ":".join(without_md.parts)

    # A command has no second name, so we return its name twice.
    return name, name


# commands_on(): every command and skill file this person has, personal ones first.
#   def commands_on(...)  makes a function with this name; menu() runs
#                         it, and so do the tests
#   laptop: Laptop        input: one person's laptop, Ben's or Dana's
#   -> list[Command]      returns one Command for each file found
def commands_on(laptop: Laptop) -> list[Command]:
    # We start with an empty list, found, that add() fills.
    found: list[Command] = []

    # add(): appends every skill and command file below one .claude folder that this person has.
    #   def add(...)  a function inside commands_on()
    #   level: str    input: "personal" or "project"
    #   base: Path    input: the .claude folder, "laptops/dana/.claude"
    #   shown: str    input: what goes before the path: "~/" or ""
    #   has           input: a function that says True for a file they have
    #   -> None       returns nothing: it appends to found
    def add(level: str, base: Path, shown: str, has) -> None:
        # We go through every skills/<name>/SKILL.md, then every .md file anywhere below commands/, each list sorted.
        #   (base / "skills").glob("*/SKILL.md")  every skill's SKILL.md
        #   (base / "commands").rglob("*.md")     every .md below commands/
        #   sorted(...)                           the files in order of path
        #   [*A, *B]                              A's files, then B's
        for file in [*sorted((base / "skills").glob("*/SKILL.md")), *sorted((base / "commands").rglob("*.md"))]:
            # We write the file's place as it is inside .claude/, e.g. ".claude/commands/review.md".
            #   file.relative_to(base)  the path below .claude/
            #   .as_posix()             written with / between folders
            #   f".claude/{...}"        with ".claude/" in front
            place = f".claude/{file.relative_to(base).as_posix()}"

            # If this person has the file (the has function says True), we read it and add it.
            if has(place):
                # config_files.read(file) splits the file into its fields (between the --- lines) and the text below them; we fill two names at once.
                fields, text = config_files.read(file)

                # names_of() gives the name you type after the / and the second name; we fill two names at once.
                name, also = names_of(file, base, fields)

                # If the file is named SKILL.md, it is a skill.
                if file.name == "SKILL.md":
                    kind = "skill"
                else:
                    # Any other .md file is a command.
                    kind = "command"

                # We append one Command; its path is shown + place, e.g. "~/" + ".claude/commands/review.md" for a personal file.
                found.append(Command(name, also, level, kind, shown + place, fields, text))

    #   Good practice: keep only your personal commands in ~/.claude/commands/; that folder is outside the repository, so git never shares it with the team.

    #   Bad practice: saving a team command in your home folder and pushing: teammates pull nothing, and their /review runs something other than yours.

    # Step 1:

    # add() reads the person's own ~/.claude/ (laptop.home) first, as "personal"; every file there counts.
    #   laptop.home / ".claude"  the home's .claude: "laptops/dana/.claude"
    #   "~/"                     goes before the path: "~/.claude/..."
    #   lambda place: True       a small function that always says True
    add("personal", laptop.home / ".claude", "~/", lambda place: True)

    #   Good practice: commit shared commands to the project's .claude/commands/ and keep that folder out of .gitignore, so every git pull gives everyone the same command.

    #   Bad practice: letting .gitignore cover .claude/: the command stays on its author's laptop, and nobody else can type it.

    # Step 3:

    # Then add() reads the project's .claude/, as "project"; a file counts only if .gitignore doesn't leave it out.
    #   laptop.project / ".claude"  the repository's .claude folder
    #   ""                          nothing goes before the path
    #   lambda place: ...           True for a file they have
    #   hidden_by(...)              True when a line of laptop.left_out
    #                               (the .gitignore lines) matches place
    #   not ...                     False for a hidden file: it is left out
    add("project", laptop.project / ".claude", "", lambda place: not config_files.hidden_by(laptop.left_out, place))

    # We return every file found, personal ones first.
    return found


# menu(): the file that runs for each name; one name can be in two places, and only one of them runs.
#   def menu(...)          makes a function with this name; runs() and
#                          team_commands.py run it, and so do the tests
#   laptop: Laptop         input: one person's laptop, Ben's or Dana's
#   -> dict[str, Command]  returns {name: the file that runs},
#                          {"review": <.claude/commands/review.md>, ...}
def menu(laptop: Laptop) -> dict[str, Command]:
    # commands_on(laptop) gives every command and skill file this person has.
    found = commands_on(laptop)

    #   Good practice: give your personal version of a team command a name of its own, such as /my-review, so both can run and neither hides the other.

    #   Bad practice: keeping a personal file with the same name as the team's: only one of them runs, and you may never notice the team's version change.

    # Step 4:

    # We sort skills before commands, and within each, personal files before project ones.
    #   key=lambda one: (...)    sorts by two values, the first one first
    #   one.kind != "skill"      False for a skill, so skills go first
    #   one.level != "personal"  False for a personal file: it goes first
    found.sort(key=lambda one: (one.kind != "skill", one.level != "personal"))

    # We start an empty dict, first, for the file that runs under each name.
    first: dict[str, Command] = {}

    # The decision: setdefault(one.name, one) keeps the first file for each name, so a later file with the same name never runs.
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
