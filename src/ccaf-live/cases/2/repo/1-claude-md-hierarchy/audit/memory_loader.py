"""
C2.1 · What Claude Code loads, worked out from the files: at the start, and when a file is opened

  at_launch(machine)                    before the first message: the user level, then the project level
  on_open(machine, "src/api/users.js")  when Claude reads or edits a file: folder files and path rules

It follows https://code.claude.com/docs/en/memory and never starts Claude Code. Left out, because this team has none
of them: a CLAUDE.md managed by the company, AGENTS.md, memory files in the folders above the project, and rules in a
sub-folder's own .claude/rules/. It reads nothing outside the project: the home folders are pretend ones in machines/.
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


def load(machine: Machine, path: Path, hops: int = 0) -> list[Loaded]:
    """One memory file and the files it imports. A file this machine doesn't have loads nothing."""
    name = name_on(machine, path)
    if name is None:
        return []
    found = [Loaded(name, visible(path))]
    prose = re.sub(r"^```.*?^```|`[^`\n]*`", "", found[0].text, flags=re.S | re.M)  # in code, @path is only text
    for target in IMPORT.findall(prose) if hops < MAX_HOPS else []:
        # Step 3: An import path is worked out on the machine that reads it. ~ is that person's own home folder, so
        # @~/.claude/CLAUDE.md in a shared file names another file on every laptop, never the lead's.
        source = machine.home / target[2:] if target.startswith("~/") else path.parent / target
        found += load(machine, source.resolve(), hops + 1)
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


def at_launch(machine: Machine) -> list[Loaded]:
    """What is in the conversation before the first message, in order. The files add up; none replaces another."""
    root = machine.repo.root
    always = [rule for paths, rule in rules(machine) if not paths]  # a rule without paths loads like a CLAUDE.md
    # Step 1: The user level loads first. It is read from this person's own home folder, so what is written there
    # loads in every project they open, and on nobody else's machine.
    found = load(machine, machine.home / ".claude" / "CLAUDE.md")
    found += [rule for rule in always if rule.name.startswith("~/")]

    # Step 5: Then the project level, from this person's copy of the repository. It can be CLAUDE.md or
    # .claude/CLAUDE.md. It is the same for everybody, because git gives everybody the same files.
    for name in ("CLAUDE.md", ".claude/CLAUDE.md"):
        found += load(machine, root / name)
    found += [rule for rule in always if not rule.name.startswith("~/")]
    found += load(machine, root / "CLAUDE.local.md")  # personal notes for one project; .gitignore should list it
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
