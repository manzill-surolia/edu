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

    # __init__(): starts a new session with what Claude Code loads before any file is used.
    #   def __init__(...)  makes the function that Session(setup) runs;
    #                      main(), write_a_new_test() and after_opening()
    #                      in checks/which_rules.py call it that way
    #   self               the new Session object it fills: self.rules
    #                      and self.context
    #   setup: Setup       input: the instruction files of one folder,
    #                      read_setup(PROJECT)
    def __init__(self, setup: Setup):
        # We keep the project's rules in self.rules, so use() can look for the path rules later.
        self.rules = setup.rules

        #   Good practice: Keep CLAUDE.md to what every session needs, because Claude Code loads all of it when the session starts, before the model opens any file.

        #   Bad practice: One CLAUDE.md with every area's test conventions puts the API and database rules into a session about a React button.

        # Step 1:

        # self.context starts as a dict that holds the whole CLAUDE.md, which loads at the start of every session.
        self.context = {"CLAUDE.md": setup.claude_md}

        # We start an empty dict for the rules that load at the start too.
        rules_without_paths = {}

        # We go through the project's rules (setup.rules) one at a time, in their order.
        for rule in setup.rules:
            # A rule without paths loads at the start, so we add its name and text to rules_without_paths; a rule with paths waits for use(tool, path).
            if not rule.paths:
                rules_without_paths[rule.name] = rule.text

        # We add those rules to self.context (`|=` adds the new dict's items to the dict).
        self.context |= rules_without_paths

    # use(): the model uses a tool on one file; it returns the names of the rules that arrive with the tool's result.
    #   def use(...)  makes a function with this name; after_opening() and
    #                 write_a_new_test() in checks/which_rules.py call it
    #   self          the Session it works on
    #   tool: str     input: the tool the model uses, "Read"
    #   path: str     input: the file, "src/models/User.test.js"
    #   -> list[str]  returns the names of the new rules,
    #                 ["testing-database.md"]
    def use(self, tool: str, path: str) -> list[str]:
        # We find the path rules whose patterns match this file with rules_for().
        found = rules_for(path, self.rules)

        #   Good practice: Let the file's path choose which conventions load, with paths in a rule's frontmatter, instead of asking the model to work out the area itself.

        #   Bad practice: Writing "for model tests, use the database set" in CLAUDE.md leaves the model to infer the area from the file name, and it can pick the wrong set.

        # Step 4:

        # We start an empty list for the rules that are new in this session.
        new = []

        # We go through the matching rules one at a time, in their order.
        for rule in found:
            # Only a Read, Write or Edit of the file brings its rule in, and a rule already in self.context comes only once: if both hold, we add the rule to new.
            #   tool in ("Read", ...)          True for a file tool
            #   rule.name not in self.context  True when not loaded yet
            if tool in ("Read", "Write", "Edit") and rule.name not in self.context:
                new.append(rule)

        # The new rules join self.context (`|=` adds them to the dict) and stay there for the rest of the session.
        #   {rule.name: rule.text for ...}  a new dict: name -> text
        #   self.context |= ...             adds its items to self.context
        self.context |= {rule.name: rule.text for rule in new}

        # We return the names of the new rules to the caller (the brackets are a short for loop).
        return [rule.name for rule in new]


def conventions(context: dict[str, str]) -> dict[str, str]:
    """The sets of test conventions in a context, {area: text}. A set starts at a heading such as "## API tests"."""
    whole = "\n".join(context.values())
    return {m[1].lower(): m[2].strip() for m in re.finditer(r"^#{1,2} (\w+) tests\b[^\n]*\n(.*?)(?=^#{1,2} |\Z)", whole, re.S | re.M)}
