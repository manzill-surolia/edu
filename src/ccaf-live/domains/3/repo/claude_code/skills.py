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


def find(disk: dict[str, str]) -> dict[str, Command]:
    """Every command and skill that one person can type, by its name. `disk` is what that person's laptop has."""
    found = {}
    # Step 1: Put project-scoped commands in .claude/commands/, shared via version control; user-scoped commands stay personal.
    #
    #   Before, /summarize-pr was in Nadia's ~/.claude/commands/. Only she could type it: Tomas, Ines, Kofi, Mila and Sam couldn't, and no update of hers ever reached them. A file in the project's .claude/commands/ is in git instead, so every clone has it on the first day.
    #
    #   Good practice: put the team's commands and skills in the project's .claude/commands/ and .claude/skills/ and commit them, so every teammate can type them.
    #   Bad practice: keeping a team command in your own ~/.claude/commands/: only you can run it, and teammates never get it or your updates to it.
    #
    #   So Claude Code decides who has a command by the folder its file is in, and the team's commands go into .claude/commands/ and .claude/skills/: find(disk) lists every command and skill that one person can type.
    # PLACES is the four folders Claude Code looks in: the two in .claude/ come with the clone, the two in ~/.claude/ are on one laptop.
    for folder, kind in PLACES:
        # `disk` is what this person's laptop has, so a file in somebody else's home folder is never found here.
        for place in sorted(p for p in disk if p.startswith(folder)):
            path = place.removeprefix(folder)
            # A skill is a folder with a SKILL.md; another file in that folder belongs to the skill and is no command.
            if kind == "skill" and not re.fullmatch(r"[^/]+/SKILL\.md", path):
                continue
            # split_frontmatter(text) gives the fields between the --- lines, and the text that Claude gets.
            fields, body = split_frontmatter(disk[place])
            # commands/api/endpoint.md is /api:endpoint; a skill has the name of its folder, or the one in `name`.
            name = path.removesuffix(".md").replace("/", ":") if kind == "command" else fields.get("name") or path.split("/")[0]
            # A later place with the same name replaces an earlier one: a personal skill named like the team's hides it, for that person only.
            found[name] = Command(name, kind, place, fields, body)
    return dict(sorted(found.items()))


def at_start(commands: dict[str, Command]) -> list[str]:
    # Step 2: Choose skills for on-demand invocation for task-specific workflows, CLAUDE.md for always-loaded universal standards.
    #
    #   The first repair put the text of all four commands into CLAUDE.md. Then every session carries thousands of characters more, whether it needs them or not, and still nobody can type /summarize-pr: a slash only finds files. A skill costs one line until somebody uses it: Claude sees its name and description at the start, and the full text only when it runs.
    #
    #   Good practice: keep always-true standards in CLAUDE.md and task workflows in skills, because Claude sees only a skill's name and description until it is used.
    #   Bad practice: pasting every workflow into CLAUDE.md: each session carries all of it whether it needs it or not, and still nobody can type it as a slash command.
    #
    #   So CLAUDE.md keeps the standards that hold in every session, and each job is a command or a skill: at_start(commands) builds the one line per command that every session starts with.
    # One line each, "- name: description"; a command with disable-model-invocation gets none, because only a person starts it.
    return [f"- {c.name}: {c.description}" for c in commands.values() if not c.is_on("disable-model-invocation")]


def prompt_for(command: Command, typed: str, shell: Callable[[str], str]) -> str:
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
