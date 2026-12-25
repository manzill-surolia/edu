"""
Which memory files Claude Code loads, in which order, and for whom.

It reads this project's own CLAUDE.md files, imports and settings.
  - At launch: the user, project and local levels, with their imports.
  - Later: a folder's CLAUDE.md, once Claude opens a file there.
  - Then what Priya has and Tom doesn't, and what settings enforce.

Run:
  python -m checks.what_loads   reads this project's own files, never
                                calls Claude
  For the real thing: start claude in this folder and type /context all
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from checks import config_reader
from checks.config_reader import PROJECT, tokens, visible_text

MAX_HOPS = 4  # an import can import again, up to four hops deep
IMPORT = re.compile(r"(?:^|(?<=\s))@((?:\\ |[^\s\\])+)", re.M)


def size(files: list[Path]) -> int:
    return tokens("".join(visible_text(f) for f in files))


def show(step: int, label: str, path: Path, home: Path | None = None, say=print) -> None:
    name = f"~/{path.relative_to(home).as_posix()}" if home else path.relative_to(PROJECT).as_posix()
    say(f"[{step}] {label:<9}{name}")


def with_imports(path: Path, hops: int = 0, say=print) -> list[Path]:
    """The file and everything it imports.

    A path is relative to the file that names it, not to where you started
    claude. In a code span or a fenced block a path is only text.
    """
    body = re.sub(r"```.*?```|`[^`\n]*`", "", visible_text(path), flags=re.S)
    found = [path]
    for target in IMPORT.findall(body) if hops < MAX_HOPS else []:
        imported = (path.parent / Path(target.replace("\\ ", " ")).expanduser()).resolve()
        show(3, f"  hop {hops + 1}", imported, say=say)
        found += with_imports(imported, hops + 1, say)
    return found


def load_at_launch(home: Path, fresh_clone: bool = False, say=print) -> list[Path]:
    """What is in context before the first message, broadest level first.

    Real Claude Code starts with the company's managed CLAUDE.md, if any,
    and also reads the folders above the project.
    If two files disagree, nothing decides for Claude: keep them consistent.
    """
    loaded: list[Path] = []
    user_file = home / ".claude" / "CLAUDE.md"
    if user_file.is_file():
        show(1, "user", user_file, home, say)
        loaded += with_imports(user_file, say=say)

    for shared in (PROJECT / "CLAUDE.md", PROJECT / ".claude" / "CLAUDE.md"):  # the project level can be in either place
        if shared.is_file():
            show(2, "project", shared, say=say)
            loaded += with_imports(shared, say=say)
    for rule in sorted((PROJECT / ".claude" / "rules").rglob("*.md")):
        if not config_reader.read(rule)[0].get("paths"):  # a rule with paths waits for a matching file
            show(2, "project", rule, say=say)
            loaded.append(rule)

    local = PROJECT / "CLAUDE.local.md"
    if local.is_file() and not fresh_clone:  # git never had it, so a fresh clone doesn't either
        show(4, "local", local, say=say)
        loaded += with_imports(local, say=say)
    return loaded


def load_for_file(opened: str, say=print) -> list[Path]:
    """The folder files that join when Claude reads or edits `opened`, top folder first, each with its imports."""
    folders = [PROJECT / p for p in reversed(Path(opened).parents) if p != Path(".")]
    found = [f / name for f in folders for name in ("CLAUDE.md", "CLAUDE.local.md") if (f / name).is_file()]
    loaded: list[Path] = []
    for path in found:
        show(5, "folder", path, say=say)
        loaded += with_imports(path, say=say)
    return loaded


#   Good practice: compare what a fresh clone loads with what loads for you, because the model follows only the instructions that reach it, and a missing rule gives no error.

#   Bad practice: assuming teammates get the same instructions you do: a rule in your user file never reaches their Claude Code, and their answers quietly break the standard.

# never_reach(): lists the rules that load for me (Priya) but never reach a teammate (Tom).
#   def never_reach(...)  makes a function with this name; main() runs
#                         it with what loads for Tom and for Priya
#   teammate: list[Path]  input: the files that load for Tom, such as
#                         CLAUDE.md and docs/coding-standards.md
#   me: list[Path]        input: the files that load for Priya, her
#                         ~/.claude/CLAUDE.md and CLAUDE.local.md too
#   -> list[str]          returns her rules that Tom never gets:
#                         ["- Explain a change in two sentences ...", ...]
def never_reach(teammate: list[Path], me: list[Path]) -> list[str]:
    # Step 6:

    # We start an empty list for every line of the teammate's loaded files.
    theirs = []

    # We go through the teammate's files one at a time, in the order they loaded.
    for f in teammate:
        # visible_text(f) gives the file as the model gets it, so a comment Claude Code strips doesn't count.
        text = visible_text(f)

        # We go through the text's lines; splitlines() cuts it at each line break.
        for line in text.splitlines():
            # append() adds the line to theirs.
            theirs.append(line)

    # We start an empty list for Priya's rules.
    mine = []

    # We go through her files (me) one at a time, in the order they loaded.
    for f in me:
        # visible_text(f) gives the file as the model gets it.
        text = visible_text(f)

        # We go through the text's lines, one at a time.
        for line in text.splitlines():
            # A rule is a line that starts with "- "; if this one does, append() adds it to mine.
            if line.startswith("- "):
                mine.append(line)

    # We start an empty list for her rules that never reach the teammate.
    missing = []

    # We go through her rules one at a time.
    for rule in mine:
        # If the rule is not one of the teammate's lines (theirs), it never reaches him, so we add it.
        if rule not in theirs:
            missing.append(rule)

    # We return those rules; a script can't tell taste from a misplaced standard, so it only lists them.
    return missing


#   Good practice: turn a "never" that must hold into a deny rule and an "every time" into a hook in settings.json, because Claude Code enforces those; CLAUDE.md is only advice.

#   Bad practice: writing "Never read .env" only in CLAUDE.md: the model usually obeys, but nothing stops it the one time it doesn't.

# enforced(): lists, as lines of text, what Claude Code enforces from settings.json.
#   def enforced(...)  makes a function with this name; main() runs it
#   settings: dict     input: .claude/settings.json read into a dict:
#                      {"permissions": {...}, "hooks": {...}}
#   -> list[str]       returns one line per deny rule and per hook:
#                      "after every Edit|Write: pnpm tsc --noEmit ..."
def enforced(settings: dict) -> list[str]:
    # Step 7:

    # We write one "never" line for each deny rule in the settings (the brackets are a short for loop).
    #   settings["permissions"]["deny"]  the deny rules: ["Read(./.env)"]
    #   f"never with ...: {rule}"        one line, the rule filled in
    #   for rule in ...                  once for each deny rule
    never = [f"never with Claude's file tools: {rule}" for rule in settings["permissions"]["deny"]]

    # We start always as an empty list, for the PostToolUse hooks: after every Edit or Write, Claude Code runs the type check itself.
    always = []

    # We go through each group under settings["hooks"]["PostToolUse"]; a group names its matcher once and lists the hooks that run for it.
    for group in settings["hooks"]["PostToolUse"]:
        # For each hook in the group, append adds one line: the group's matcher and the hook's command.
        for hook in group["hooks"]:
            always.append(f"after every {group['matcher']}: {hook['command']}")

    # We return both lists joined with +, the rules Claude Code enforces for Priya and for Tom alike.
    return never + always


def main() -> None:
    from demo.config_session import LEGACY_FILE, PRIYA, TOM
    from explain import explained

    say = explained({
        1: "The user file loads first and applies to all her projects. Git never shares it, so nobody else gets it.",
        2: "The project files are in git, so everyone who clones the repository gets them. Team standards belong here.",
        3: "An import loads at launch with the file that names it. It keeps that file tidy but saves no context.",
        4: "Personal notes for this one project. Git ignores the file, so no teammate gets it.",
        5: "This file waits until Claude reads or edits a file in its folder. Until then it costs no context.",
        6: "Rules that only Priya has are her own taste or a team standard in the wrong file. A person has to decide.",
        7: "Claude usually follows CLAUDE.md, but not always. Claude Code enforces these settings, whatever Claude decides.",
    })
    print("Priya starts claude in the project")
    priya = load_at_launch(PRIYA, say=say)
    imported = [f for f in priya if f.parent.name == "docs"]
    print(f"      {len(priya)} files, about {size(priya)} tokens before her first message")
    print(f"      ({size(imported)} of them come from the imports)")

    print(f"\nClaude opens {LEGACY_FILE}")
    load_for_file(LEGACY_FILE, say)

    print("\nTom joins, clones the repository and starts claude")
    tom = load_at_launch(TOM, fresh_clone=True, say=say)

    say("\n[6] Tom's Claude never sees these rules:")
    for rule in never_reach(tom, priya):
        print(f"      {rule}")

    settings = json.loads((PROJECT / ".claude" / "settings.json").read_text(encoding="utf-8"))
    say("\n[7] .claude/settings.json, enforced for both of them:")
    for line in enforced(settings):
        print(f"      {line}")


if __name__ == "__main__":
    main()
