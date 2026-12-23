"""
S2.1 · CLAUDE.md levels and imports: what loads, in which order
Domain 3 · Claude Code Configuration & Workflows (20%)

WHAT THE EXAM TESTS
  - Three levels: user (~/.claude/CLAUDE.md, only you), project
    (CLAUDE.md or .claude/CLAUDE.md, shared through git), folder (a
    CLAUDE.md in a subfolder, loaded when Claude works with files
    there). They add up: none replaces another.
  - @path imports and .claude/rules/ split a long CLAUDE.md by topic. A
    folder's CLAUDE.md can import just the standards that folder needs.
  - A preference goes in CLAUDE.md, a prohibition in a deny rule, and an
    action that must run every time in a hook. Claude Code enforces the
    last two, whatever Claude decides.
  - /memory is the exam's answer to "which files did it load?". Today
    /context all is the better check: /memory also lists places where
    you have no file yet.

KEY IDEAS
  - A new teammate gets what is in git. A standard in somebody's
    ~/.claude/ is personal, so move it to the project's CLAUDE.md or
    .claude/rules/.
  - Distractor: "send everyone the file to copy into ~/.claude/". Wrong:
    every laptop has its own copy, and the next change reaches nobody.
  - Distractor: "move half of CLAUDE.md into imports to save context".
    Wrong: imports load at launch too. A rule with paths: loads later.
  - Distractor: "write NEVER read .env in CLAUDE.md, in capitals".
    Wrong: CLAUDE.md is a request, and Claude can still do it. Use a
    deny rule.

RUN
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
    """The file and everything it imports. A path is relative to the file that names it, not to where you started
    claude. In a code span or a fenced block a path is only text."""
    body = re.sub(r"```.*?```|`[^`\n]*`", "", visible_text(path), flags=re.S)
    found = [path]
    for target in IMPORT.findall(body) if hops < MAX_HOPS else []:
        imported = (path.parent / Path(target.replace("\\ ", " ")).expanduser()).resolve()
        show(3, f"  hop {hops + 1}", imported, say=say)
        found += with_imports(imported, hops + 1, say)
    return found


def load_at_launch(home: Path, fresh_clone: bool = False, say=print) -> list[Path]:
    """What is in context before the first message, broadest level first. Real Claude Code starts with the
    company's managed CLAUDE.md, if there is one, and also reads the folders above the project. If two files
    disagree, nothing decides for Claude, so keep them consistent."""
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
        if not config_reader.read(rule)[0].get("paths"):  # a rule with paths waits for a matching file: page S2.2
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


def never_reach(teammate: list[Path], me: list[Path]) -> list[str]:
    # Step 6: Compare what two people get. A rule that only one of them has is either personal taste (fine) or a
    # team standard in the wrong file. A script can't tell which, so it lists them for a person to decide.
    theirs = [line for f in teammate for line in visible_text(f).splitlines()]
    mine = [line for f in me for line in visible_text(f).splitlines() if line.startswith("- ")]
    return [rule for rule in mine if rule not in theirs]


def enforced(settings: dict) -> list[str]:
    # Step 7: All of the files above are text that Claude usually follows. Settings are carried out by Claude Code,
    # whatever Claude decides. So "never" is a deny rule and "every time" is a hook. When the types don't fit, this
    # hook exits with 2, and that shows Claude the errors. A Read deny rule blocks Claude's file tools and the file
    # commands Claude Code recognises (cat, head ...), not a script that opens the file itself; for a limit from the
    # operating system, turn on the sandbox.
    never = [f"never with Claude's file tools: {rule}" for rule in settings["permissions"]["deny"]]
    always = [f"after every {group['matcher']}: {hook['command']}"
              for group in settings["hooks"]["PostToolUse"] for hook in group["hooks"]]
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
