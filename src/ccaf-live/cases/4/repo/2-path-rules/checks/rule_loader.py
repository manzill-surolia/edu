"""
What Claude Code loads: at a session's start, and when Claude uses a file.

  session = Session(read_setup(PROJECT))
      a new session: CLAUDE.md, and the rules without paths
  session.use("Read", "src/models/User.test.js")
      the rules this brings in: ["testing-database.md"]

It follows https://code.claude.com/docs/en/memory; it never starts
Claude Code. Left out, as this project has none of them:
  - your own ~/.claude/, CLAUDE.local.md, .claude/CLAUDE.md,
  - imports, and a CLAUDE.md in a folder of src/.
"""

from __future__ import annotations

import posixpath
import re
from dataclasses import dataclass
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
MEANS = {"**/": "(?:.*/)?", "**": ".*", "*": "[^/]*", "?": "[^/]"}


@dataclass(frozen=True)
class Rule:
    name: str  # testing-api.md
    paths: tuple[str, ...]  # its patterns; without any, the rule loads at the start of every session
    text: str  # what reaches Claude: the file without its frontmatter


@dataclass(frozen=True)
class Setup:
    """The instruction files of one project folder."""
    claude_md: str
    rules: tuple[Rule, ...]


def read_setup(folder: Path) -> Setup:
    """CLAUDE.md as Claude gets it, without block comments (except in a code block), and every rule in .claude/rules/."""
    text = (folder / "CLAUDE.md").read_text(encoding="utf-8")
    text = re.sub(r"(^```.*?^```)|^<!--.*?-->\n?", lambda m: m[1] or "", text, flags=re.S | re.M)
    home = folder / ".claude" / "rules"
    return Setup(text, tuple(read_rule(path.relative_to(home).as_posix(), path.read_text(encoding="utf-8"))
                             for path in sorted(home.rglob("*.md"))))


def read_rule(name: str, source: str) -> Rule:
    """`paths` is the only field Claude Code reads from a rule. A field with another name is ignored, without an error."""
    lines = source.splitlines()
    if not lines or lines[0] != "---" or "---" not in lines[1:]:
        return Rule(name, (), source)
    end, key, paths = lines.index("---", 1), "", []
    for line in lines[1:end]:
        line = re.sub(r"(^|\s)#.*", "", line).strip()
        if line and not line.startswith("- "):
            key, _, line = (part.strip() for part in line.partition(":"))
        if line and key == "paths":
            paths += read_patterns(name, line)
    return Rule(name, tuple(paths), "\n".join(lines[end + 1:]).strip() + "\n")


def read_patterns(name: str, value: str) -> list[str]:
    """The three ways to write them: one `- "pattern"` per line, ["a", "b"] on one line, or one string with commas."""
    in_list = value.startswith(("- ", "["))
    if value.startswith("[") and not value.endswith("]"):
        raise ValueError(f"{name}: this reader needs a [list] on one line")
    value = value.removeprefix("- ").strip().removeprefix("[").removesuffix("]")
    found = [part.strip() for part in re.split(r",(?![^{]*\})", value) if part.strip()]  # not the comma in {ts,tsx}
    for part in found:
        if in_list and part.startswith("*"):  # in YAML an unquoted * starts something else, so the pattern is lost
            raise ValueError(f"{name}: put quotes around {part}")
    return [part.strip("\"'") for part in found]


def matches(pattern: str, file: str) -> bool:
    """One pattern, one file, both from the project's folder. ** crosses folders and * doesn't. {ts,tsx} is one of the
    two. A pattern without a slash (*.test.js) matches in every folder."""
    if "[" in pattern or pattern.startswith("!"):
        raise ValueError(f"this reader doesn't know the pattern {pattern}")  # better no answer than a wrong one
    if group := re.search(r"\{([^{}]*)\}", pattern):
        return any(matches(pattern[:group.start()] + part + pattern[group.end():], file) for part in group[1].split(","))
    pattern = pattern[1:] if pattern.startswith("/") else pattern if "/" in pattern else f"**/{pattern}"
    regex = "".join(MEANS.get(part, re.escape(part)) for part in re.split(r"(\*\*/|\*\*|\*|\?)", pattern))
    return re.fullmatch(regex, file) is not None


def project_path(path: str) -> str:
    """One spelling for a file of the project. No path, or a path that leads out of the project, is an error: it would
    look like a test file that has no rule."""
    if not isinstance(path, str) or not path.strip():
        raise ValueError(f"this needs the path of a file, not {path!r}")
    clean = posixpath.normpath(path.strip().replace("\\", "/"))
    if clean.startswith(("/", "~", "..")) or clean == "." or re.match(r"[A-Za-z]:", clean):
        raise ValueError(f"not a path inside the project: {path}")
    return clean


def rules_for(path: str, rules: tuple[Rule, ...]) -> list[Rule]:
    """The path rules that match one file."""
    file = project_path(path)
    return [rule for rule in rules if any(matches(pattern, file) for pattern in rule.paths)]


class Session:
    """One conversation. `context` is what Claude has read of the instruction files so far: {file: text}."""

    def __init__(self, setup: Setup):
        self.rules = setup.rules
        # Step 1: Start from a monolithic CLAUDE.md that lists all conventions: it loads whole at the start of every session.
        #
        #   Claude Code reads CLAUDE.md as soon as a session starts, before Claude has opened a single file. In the old setup that one file held the test conventions of all three areas, so a session about one React button carried the API and database sets too, needed or not.
        #
        #   Good practice: Keep CLAUDE.md to what every session needs, because Claude Code loads all of it when the session starts, before Claude opens any file.
        #   Bad practice: One CLAUDE.md with every area's test conventions puts the API and database rules into a session about a React button.
        #
        #   To show what Claude has to go by, the code loads the files the way Claude Code does at that moment: Session(setup) starts self.context with CLAUDE.md and every rule that has no paths.
        # CLAUDE.md goes in whole, as setup.claude_md, which read_setup(folder) has already cleared of its <!-- --> comments.
        self.context = {"CLAUDE.md": setup.claude_md}
        # A rule without paths loads the same way, at the start; a rule with paths waits for use(tool, path).
        self.context |= {rule.name: rule.text for rule in setup.rules if not rule.paths}

    def use(self, tool: str, path: str) -> list[str]:
        """Claude uses a tool on one file. Returns the rules that arrive with the tool's result."""
        found = rules_for(path, self.rules)
        # Step 4: Let path-scoped rules load only when Claude edits files that match their globs, or reads or writes them.
        #
        #   When Claude opens src/models/User.test.js, Claude Code looks at its path, finds the one rule whose patterns match it, testing-database.md, and adds that rule with the tool's result. No inference needed: Claude doesn't guess the area from the file name, because the path has already chosen.
        #
        #   Good practice: Let the file's path choose which conventions load, with paths in a rule's frontmatter, instead of asking Claude to work out the area itself.
        #   Bad practice: Writing "for model tests, use the database set" in CLAUDE.md leaves Claude to infer the area from the file name, and it can pick the wrong set.
        #
        #   Here a rule arrives once, with a Read, Write or Edit of a matching file: use(tool, path) returns the rules that one tool call on one file brings in.
        # Read, Write and Edit bring a rule in (so does cat or head of that one file, left out here); sed -i brings nothing.
        # A rule comes once; after /compact, Claude Code loads it again when Claude next works with a matching file.
        new = [rule for rule in found if tool in ("Read", "Write", "Edit") and rule.name not in self.context]
        # The new rules join self.context and stay there for the rest of the session; their names go back to the caller.
        self.context |= {rule.name: rule.text for rule in new}
        return [rule.name for rule in new]


def conventions(context: dict[str, str]) -> dict[str, str]:
    """The sets of test conventions in a context, {area: text}. A set starts at a heading such as "## API tests"."""
    whole = "\n".join(context.values())
    return {m[1].lower(): m[2].strip() for m in re.finditer(r"^#{1,2} (\w+) tests\b[^\n]*\n(.*?)(?=^#{1,2} |\Z)", whole, re.S | re.M)}
