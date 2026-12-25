"""
What Claude Code loads, worked out from the files.

  at_launch(machine)                    at the start: user, then project
  on_open(machine, "src/api/users.js")  on a file: folder files, path rules

It follows https://code.claude.com/docs/en/memory; it never runs Claude.
  - Left out, as this team has none: a company-managed CLAUDE.md,
    AGENTS.md, memory files above the project, a sub-folder's rules.
  - It reads nothing outside the project: the homes are in machines/.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

PROJECT = Path(__file__).resolve().parents[1]
IMPORT = re.compile(r"(?:^|(?<=\s))@([^\s`]+)", re.M)  # @path/to/file, at the start of a word
MAX_HOPS = 4  # an imported file can import again, up to four hops deep


def matches(pattern: str, path: str) -> bool:
    """One glob, from a rule's `paths` or from .gitignore. ** crosses folders and * doesn't. Without a slash it matches
    in every folder; with one it starts at the project's folder. {ts,tsx} stands for either ending."""
    if group := re.search(r"\{([^{}]*)\}", pattern):
        return any(matches(pattern[:group.start()] + part + pattern[group.end():], path) for part in group[1].split(","))
    pattern = pattern[1:] if pattern.startswith("/") else pattern if "/" in pattern else f"**/{pattern}"
    regex = "".join({"**/": "(?:.*/)?", "**": ".*", "*": "[^/]*", "?": "[^/]"}.get(part, re.escape(part))
                    for part in re.split(r"(\*\*/|\*\*|\*|\?)", pattern))
    return re.fullmatch(regex, path) is not None


@dataclass(frozen=True)
class Repo:
    """One person's copy of the repository. `without` holds .gitignore lines: what they match is not in this copy."""
    root: Path
    without: tuple[str, ...] = ()

    def has(self, name: str) -> bool:
        parts = name.split("/")
        for i in range(1, len(parts) + 1):  # as in git, from the top folder down: a hidden folder hides all it holds
            place, is_folder, hidden = "/".join(parts[:i]), i < len(parts), False
            for line in self.without:  # the last line that matches decides, and "!" takes a file or folder back in
                if matches(line.lstrip("!").rstrip("/"), place) and (is_folder or not line.endswith("/")):
                    hidden = not line.startswith("!")
            if hidden:
                return False
        return (self.root / name).is_file()

    def files(self, folder: str) -> list[str]:
        found = [p.relative_to(self.root).as_posix() for p in (self.root / folder).rglob("*")]
        return sorted(name for name in found if self.has(name))


def clone(root: Path) -> Repo:
    """What a teammate has after git clone or git pull: everything except what .gitignore lists."""
    ignore = root / ".gitignore"
    lines = ignore.read_text(encoding="utf-8").splitlines() if ignore.is_file() else []
    return Repo(root, tuple(line.strip() for line in lines if line.strip() and not line.startswith("#")))


@dataclass(frozen=True)
class Machine:
    name: str
    home: Path  # stands in for ~ on this person's machine; it doesn't have to exist
    repo: Repo


@dataclass(frozen=True)
class Loaded:
    name: str  # as this person sees it: ~/.claude/CLAUDE.md or .claude/rules/testing.md
    text: str  # what reaches Claude


def name_on(machine: Machine, path: Path) -> str | None:
    """The file's name as this person sees it. None when this machine doesn't have it, or it is outside the project."""
    if path.is_relative_to(machine.home):
        return f"~/{path.relative_to(machine.home).as_posix()}" if path.is_file() else None
    if not path.is_relative_to(machine.repo.root):
        return None
    name = path.relative_to(machine.repo.root).as_posix()
    return name if machine.repo.has(name) else None


def visible(path: Path) -> str:
    """A memory file as Claude gets it: Claude Code strips block comments from CLAUDE.md files, except in code blocks."""
    text = path.read_text(encoding="utf-8")
    if path.name != "CLAUDE.md":
        return text
    return re.sub(r"(^```.*?^```)|^<!--.*?-->\n?", lambda m: m[1] or "", text, flags=re.S | re.M)


# load(): reads one memory file and every file it imports; a file this machine doesn't have loads nothing.
#   def load(...)     makes a function with this name; at_launch(),
#                     on_open() and audit/who_gets_it.py run it
#   machine: Machine  input: one person's laptop, "hugo"
#   path: Path        input: the file, CLAUDE.md in the project's folder
#   hops: int = 0     input: how many imports deep this file is; 0 at first
#   -> list[Loaded]   returns this file, then each file it imports
def load(machine: Machine, path: Path, hops: int = 0) -> list[Loaded]:
    # We ask name_on() for the file's name as this person sees it; it gives None when this machine doesn't have the file.
    name = name_on(machine, path)

    # If the machine doesn't have the file (name is None), we return an empty list: it loads nothing.
    if name is None:
        return []

    # We start the list with this file: its name and its text as the model gets it, from visible(path).
    #   Loaded(name, ...)  one loaded file: "CLAUDE.md" and its text
    #   [...]              a list with that one file in it
    found = [Loaded(name, visible(path))]

    # We use re.sub to cut out code blocks and `inline code` from the text, because inside code an @path is only text, not an import.
    #   re.sub(pattern, "", ...)  replaces every match with nothing
    #   ^```.*?^```               a code block, from ``` to ```
    #   `[^`\n]*`                 `inline code` on one line
    #   found[0].text             the text of this file
    #   flags=re.S | re.M         . matches new lines too; ^ starts a line
    prose = re.sub(r"^```.*?^```|`[^`\n]*`", "", found[0].text, flags=re.S | re.M)

    # If this file is already MAX_HOPS imports deep, we return it as it is: we don't follow its imports any further.
    if hops >= MAX_HOPS:
        return found

    # We go through every @path that IMPORT.findall() finds in the text, such as "~/.claude/CLAUDE.md".
    for target in IMPORT.findall(prose):
        #   Good practice: in a shared CLAUDE.md, import team standards only from files in the repository; an @~/ path reads each reader's own home, so keep it for personal notes.

        #   Bad practice: sharing standards with @~/.claude/CLAUDE.md in the project file: on a teammate's laptop it points at their own home, where the standards are not.

        # Step 3:

        # If the path starts with ~/, it points into this person's own home: we read it from machine.home, without the "~/" (target[2:]).
        if target.startswith("~/"):
            source = machine.home / target[2:]
        else:
            # If not, we read the path from the importing file's folder (path.parent).
            source = path.parent / target

        # load(machine, source.resolve(), hops + 1) reads the imported file, which may import again up to MAX_HOPS deep; a file this laptop lacks adds nothing.
        #   source.resolve()  the full path, with any ".." worked out
        #   hops + 1          one import deeper than this file
        #   found += ...      adds those files at the end of found
        found += load(machine, source.resolve(), hops + 1)

    # We return this file followed by everything it imported.
    return found


def split_rule(text: str) -> tuple[list[str], str]:
    """(paths, body) of a rule file. `paths` is the only field Claude Code reads, and the frontmatter never reaches
    Claude. It can be a list, ["a", "b"] or one `- item` per line, or one string with commas."""
    lines = text.splitlines()
    if not lines or lines[0] != "---" or "---" not in lines[1:]:
        return [], text
    end, key, paths = lines.index("---", 1), "", []
    front = re.sub(r"(^|\s)#.*", "", "\n".join(lines[1:end]), flags=re.M)
    front = re.sub(r"\[[^\]]*\]", lambda m: " ".join(m[0].split()), front)  # a list in brackets can take several lines
    for line in filter(None, map(str.strip, front.splitlines())):
        if not line.startswith("- "):
            key, _, line = (part.strip() for part in line.partition(":"))
        if key != "paths" or not line:
            continue
        in_list = line.startswith(("- ", "["))
        for item in re.split(r",(?![^{]*\})", line.removeprefix("- ").removeprefix("[").removesuffix("]")):
            if in_list and item.strip().startswith("*"):  # YAML gives * a meaning of its own, so the pattern is lost
                raise ValueError(f"put quotes around {item.strip()}, or Claude Code won't read it as a pattern")
            if path := item.strip().strip("\"'"):
                paths.append(path)
    return paths, "\n".join(lines[end + 1:]).strip() + "\n"


def rules(machine: Machine) -> list[tuple[list[str], Loaded]]:
    """Every rule file this machine has, with its paths: the person's own first, then the project's."""
    found = []
    for base in (machine.home, machine.repo.root):
        for path in sorted((base / ".claude" / "rules").rglob("*.md")):
            if name := name_on(machine, path):
                try:
                    paths, text = split_rule(path.read_text(encoding="utf-8"))
                except ValueError as problem:
                    raise ValueError(f"{name}: {problem}") from None
                found.append((paths, Loaded(name, text)))
    return found


def once(found: list[Loaded]) -> list[Loaded]:
    return list({one.name: one for one in found}.values())


# at_launch(): what is in the conversation before the first message, in order; the files add up and none replaces another.
#   def at_launch(...)  makes a function with this name; standards.py and
#                       audit/who_gets_it.py run it
#   machine: Machine    input: one person's laptop, "lead"
#   -> list[Loaded]     returns the files that load at the start, each once
def at_launch(machine: Machine) -> list[Loaded]:
    # We keep the project's folder in root, as a short name for machine.repo.root.
    root = machine.repo.root

    # We start an empty list for the rules without paths.
    always = []

    # We go through every rule file this machine has, from rules(machine): its paths and the file itself.
    for paths, rule in rules(machine):
        # If the rule has no paths, we keep it: such a rule loads at the start, like a CLAUDE.md.
        if not paths:
            always.append(rule)

    #   Good practice: put only your own preferences in ~/.claude/CLAUDE.md: it lives on your machine alone, so a teammate's Claude Code never reads a line of it.

    #   Bad practice: writing team standards in your ~/.claude/CLAUDE.md: the model follows them on your laptop only, and git never copies the file to anyone else.

    # Step 1:

    # The person's own ~/.claude/CLAUDE.md comes first: load() reads it from machine.home with all it imports, or nothing if this machine has none.
    found = load(machine, machine.home / ".claude" / "CLAUDE.md")

    # We go through the rules without paths, in their order.
    for rule in always:
        # A rule in ~/.claude/rules/ (its name starts with "~/") loads at the start too, and it is just as private to this one machine: we add it.
        if rule.name.startswith("~/"):
            found.append(rule)

    #   Good practice: after moving instructions into the repository, check them from a teammate's fresh clone, not from your machine, which still loads your home files.

    #   Bad practice: checking only on your own laptop, where your ~/.claude/ files still load: a rule missing from the repository, or hidden by .gitignore, goes unnoticed.

    # Step 5:

    # We load the project's CLAUDE.md and .claude/CLAUDE.md from this person's copy of the repository (root), each with what it imports.
    for name in ("CLAUDE.md", ".claude/CLAUDE.md"):
        found += load(machine, root / name)

    # We go through the rules without paths again, for the project's own.
    for rule in always:
        # A rule of the project (its name doesn't start with "~/") comes next: we add it.
        if not rule.name.startswith("~/"):
            found.append(rule)

    # Then CLAUDE.local.md, a person's own notes for this project that .gitignore should list; load() adds nothing if this copy lacks it.
    found += load(machine, root / "CLAUDE.local.md")

    # once(found) keeps each file once, so a file that is imported twice is not counted twice; none of the files replaces another.
    return once(found)


def on_open(machine: Machine, opened: str) -> list[Loaded]:
    """What joins when Claude reads or edits `opened`: the CLAUDE.md of each folder above it, and the path rules that
    match it. In a session, each of them joins once."""
    folders = [folder.as_posix() for folder in reversed(PurePosixPath(opened).parents[:-1])]  # not the project's own
    found = []
    for folder in folders:
        for name in ("CLAUDE.md", ".claude/CLAUDE.md", "CLAUDE.local.md"):
            found += load(machine, machine.repo.root / folder / name)
    places = [opened, *folders]  # a pattern that names a folder is for every file in it
    return once(found + [rule for paths, rule in rules(machine) if any(matches(p, at) for p in paths for at in places)])
