"""
Commands and skills: who has which, what Claude reads, what a run may do.

It works out from the files what Claude Code does with them.
  - By the skills docs: https://code.claude.com/docs/en/skills
  - A command is one file in .claude/commands/.
  - A skill is a folder in .claude/skills/ with a SKILL.md.
  - Today both are one feature: same frontmatter, both start with /.
  - What the model leaves out is in this folder's README.
"""

from __future__ import annotations

import re
import shlex
from collections.abc import Callable
from dataclasses import dataclass
from fnmatch import fnmatchcase

from claude_code.files import split_frontmatter
from claude_code.globs import matches, outside, project_path

# Where Claude Code looks.
# When two places have the same name, the one further down this list wins.
PLACES = ((".claude/commands/", "command"), ("~/.claude/commands/", "command"),
          (".claude/skills/", "skill"), ("~/.claude/skills/", "skill"))
SHELL_LINE = re.compile(r"(?:^|(?<=\s))!`([^`\n]+)`", re.M)
PLACEHOLDER = re.compile(r"\$ARGUMENTS\[(\d+)\]|\$(\d+)|\$([A-Za-z_]\w*)")

READS = {"Read", "Grep", "Glob"}
READ_ONLY = re.compile(r"(ls|cat|head|tail|grep|wc|git grep|git log|git status)( |$)")  # a part of Claude Code's own list
FILE_COMMANDS = {"mkdir", "touch", "rm", "rmdir", "mv", "cp", "sed"}  # Bash commands that run without asking in accept edits mode

# A name for a type below.
# A function that gets the command of one !`...` line and returns its output.
ShellRunner = Callable[[str], str]


@dataclass(frozen=True)
class Command:
    name: str  # what you type after the slash
    kind: str  # "command" or "skill"
    place: str
    fields: dict  # the frontmatter
    body: str

    @property
    def description(self) -> str:
        """Without a description, Claude Code takes the first line of the text."""
        return self.fields.get("description") or next(filter(None, map(str.strip, self.body.splitlines())), "")

    def is_on(self, field: str) -> bool:
        return str(self.fields.get(field, "")).lower() in ("true", "yes", "on", "1")

    def tools(self, field: str) -> list[str]:
        """'Edit Bash(git log *)' -> ['Edit', 'Bash(git log *)']. Commas and a YAML list work too."""
        value = self.fields.get(field) or ""
        return re.findall(r"\w+(?:\([^)]*\))?", " ".join(value) if isinstance(value, list) else value)


# find(): lists every command and skill that one person can type.
#   def find(...)          makes a function with this name
#   disk: dict[str, str]   input: one person's laptop, {path: text}
#   -> dict[str, Command]  returns a dict: each name -> its Command
def find(disk: dict[str, str]) -> dict[str, Command]:
    # {} is an empty dict. It will hold: a name -> the command of that name.
    found = {}

    #   Good practice: put the team's commands and skills in the project's .claude/commands/ and .claude/skills/ and commit them, so every teammate can type them.

    #   Bad practice: keeping a team command in your own ~/.claude/commands/: only you can run it, and teammates never get it or your updates to it.

    # Step 1:

    # We go through the four places in PLACES in their order: the project's commands, the home commands, the project's skills, the home skills.
    #   for folder, kind in PLACES  takes each pair apart into two names
    #   folder                      where to look: ".claude/commands/"
    #   kind                        what is there: "command" or "skill"
    for folder, kind in PLACES:
        # We start an empty list for the files under that folder.
        paths_in_folder = []

        # We go through every path that this person's laptop has (disk); a file in somebody else's home folder is not in disk, so it is never found here.
        for disk_path in disk:
            # If the path starts with folder, we append it to paths_in_folder.
            if disk_path.startswith(folder):
                paths_in_folder.append(disk_path)

        # We go through the kept paths in a fixed order, a to z (sorted()); place is each path in turn, such as ".claude/commands/summarize-pr.md".
        for place in sorted(paths_in_folder):
            # removeprefix takes the folder off the front, so path is the name inside it, such as api/endpoint.md.
            path = place.removeprefix(folder)

            # A skill is a folder with a SKILL.md; another file in that folder belongs to the skill and is no command, so we skip it (continue).
            #   kind == "skill"    the test is for the skill places only
            #   re.fullmatch(...)  true when the whole path fits the pattern
            #   [^/]+/SKILL\.md    one folder name, then /SKILL.md
            #   not ...            turns it around: true for any other file
            #   continue           skips this file and goes on to the next
            if kind == "skill" and not re.fullmatch(r"[^/]+/SKILL\.md", path):
                continue

            # split_frontmatter(text) gives the fields between the --- lines, and the text that the model gets.
            #   disk[place]     the file's text, found by its path
            #   fields, body =  fills two names at once, in this order
            #   fields          the lines between the --- marks, as a dict
            #   body            the text under them
            fields, body = split_frontmatter(disk[place])

            # If it is a command (kind == "command"), the name to type after the slash is its path with ":" for "/": commands/api/endpoint.md is /api:endpoint.
            #   path.removesuffix(".md")  takes ".md" off: "api/endpoint"
            #   .replace("/", ":")        "api/endpoint" -> "api:endpoint"
            if kind == "command":
                name = path.removesuffix(".md").replace("/", ":")
            else:
                # If it is a skill, the name is the one in its `name` field, or else the name of its folder.
                #   fields.get("name")     a skill's own name field, if any
                #   or path.split("/")[0]  else its folder: "codebase-scan"
                name = fields.get("name") or path.split("/")[0]

            # A later place with the same name replaces an earlier one: a personal skill named like the team's hides it, for that person only.
            found[name] = Command(name, kind, place, fields, body)

    # We take the pairs out of found with found.items(): a name and its command.
    pairs = found.items()

    # We put the pairs in the order of their names with sorted(), which gives a list.
    sorted_pairs = sorted(pairs)

    # We return the commands sorted by name, made a dict again with dict().
    return dict(sorted_pairs)


#   Good practice: keep always-true standards in CLAUDE.md and task workflows in skills, because the model sees only a skill's name and description until it is used.

#   Bad practice: pasting every workflow into CLAUDE.md: each session carries all of it whether it needs it or not, and still nobody can type it as a slash command.

# at_start(): writes the lines about commands that a session starts with.
#   def at_start(...)             makes a function with this name
#   commands: dict[str, Command]  input: each name -> its Command
#   -> list[str]                  returns a list of texts, one line each
def at_start(commands: dict[str, Command]) -> list[str]:
    # Step 2:

    # We start an empty list for the lines the session starts with.
    lines = []

    # We go through the commands, each a Command, in commands.values().
    for command in commands.values():
        # If the file turns disable-model-invocation on, only a person starts the command, so it gets no line and the model never sees it; we go on to the next one (continue).
        if command.is_on("disable-model-invocation"):
            continue

        # We append one line with only the command's name and its description: "- name: description".
        lines.append(f"- {command.name}: {command.description}")

    # We return the lines, one per command the model may start.
    return lines


def prompt_for(command: Command, typed: str, shell: ShellRunner) -> str:
    """The text that Claude gets: the command's own, with your words filled in and the output of each !`...` line in the
    line's place. The text is cut at its !`...` lines first, so a !`...` that somebody types stays plain text."""
    words, names, received = words_of(typed), command.fields.get("arguments") or [], False
    names = names.split() if isinstance(names, str) else names

    def fill(found: re.Match) -> str:
        nonlocal received
        number, name = found[1] or found[2], found[3]
        if (number and int(number) >= len(words)) or (name and name not in ("ARGUMENTS", *names)):
            return found[0]  # $1 without a second word, or a $name that isn't an argument: it stays as it is
        received = True
        if number:
            return words[int(number)]  # counted from 0
        if name == "ARGUMENTS":
            return typed
        return words[names.index(name)] if names.index(name) < len(words) else ""  # a named one without a word is empty

    pieces = [PLACEHOLDER.sub(fill, piece) for piece in SHELL_LINE.split(command.body)]
    pieces[1::2] = map(shell, pieces[1::2])  # every second piece is a shell command
    return "".join(pieces) + (f"\nARGUMENTS: {typed}\n" if typed and not received else "")


def words_of(typed: str) -> list[str]:
    try:
        return shlex.split(typed)  # "two words" in quotes are one
    except ValueError:  # a quote that isn't closed
        return typed.split()


def verdict(tool: str, given: dict, command: Command | None = None, *, accept_edits: bool = False, rules: dict | None = None) -> str:
    """What Claude Code does with one tool call: "denied", "runs" or "asks". `command` is the one that runs right now,
    `rules` the permissions in settings.json. What denies is checked first, so nothing further down can open it again."""
    call = str(given.get("command" if tool == "Bash" else "file_path") or given.get("path") or "")
    allow, ask, deny = (list((rules or {}).get(kind, [])) for kind in ("allow", "ask", "deny"))
    if command:
        allow, deny = allow + command.tools("allowed-tools"), deny + command.tools("disallowed-tools")
    name, *rest = words_of(call) or [""]
    paths = [word for word in rest if not word.startswith("-")] if tool == "Bash" else [call]
    # A deny rule with a path holds for every way to that file.
    #   - Read(./.env) also stops `cat .env` and a Write to it.
    #   - Edit(./a.py) also stops `rm a.py`.
    #   - A name alone, such as Read, takes the tool away, not the shell command.
    other_ways = [("Read", path) for path in paths if tool in ("Edit", "Write", "Bash")]
    if tool == "Bash" and name in FILE_COMMANDS:
        other_ways += [("Edit", path) for path in paths]
    for rule in deny:
        if covers(rule, tool, call) or any(covers(rule, *way) for way in other_ways if tool != "Bash" or "(" in rule):
            return "denied"
    if any(covers(rule, tool, call) for rule in ask):
        return "asks"
    # Two commands in one, or an option that writes or starts something:
    # better a question than a wrong yes.
    bare = re.sub(r"'[^']*'|\"[^\"$`]*\"", "", call)  # a | in quotes is part of a pattern
    simple = not re.search(r"[;&|<>$`\n'\"]| --o| -O", bare)
    reads_only = READ_ONLY.match(call) and not (name == "git" and re.search(r"[*?[]", bare))  # *.py could become an option
    here = all(map(in_project, paths))
    if here and (tool in READS or (tool == "Bash" and simple and reads_only)):
        return "runs"
    if any(covers(rule, tool, call) for rule in allow) and (tool != "Bash" or simple):
        return "runs"
    everything = any(path.strip() and project_path(path) == "." for path in paths)  # rm -rf . is the whole project
    changes_files = tool in ("Edit", "Write") or (tool == "Bash" and simple and name in FILE_COMMANDS)
    return "runs" if accept_edits and changes_files and here and not everything else "asks"


def in_project(path: str) -> bool:
    return not path.strip() or not outside(project_path(path) + "/")


def covers(rule: str, tool: str, call: str) -> bool:
    """`Edit` covers every call of Edit, `Bash(git log *)` every git log, `Read(./.env)` one file, for Grep and Glob too.
    In the same way `Edit(./a.py)` covers Write."""
    name, _, pattern = rule.partition("(")
    pattern = pattern.removesuffix(")")
    if name != tool and not (pattern and tool in {"Read": READS, "Edit": {"Write"}}.get(name, ())):
        return False
    if tool == "Bash" and pattern:
        return fnmatchcase(call, pattern) or call == pattern.removesuffix(" *")
    return not pattern or (bool(call.strip()) and matches(pattern.removeprefix("./"), project_path(call)))
