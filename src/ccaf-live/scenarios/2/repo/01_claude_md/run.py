"""
S2.1 · CLAUDE.md levels and imports: what Claude Code loads, in which order
Scenario 2 · Code Generation with Claude Code

WHAT THE EXAM TESTS
  - Levels: user (~/.claude/CLAUDE.md, only you), project (CLAUDE.md or .claude/CLAUDE.md, shared through git),
    subfolder (loaded when Claude works with files there).
  - @path imports keep CLAUDE.md modular.
  - Exam answer for "which files did it load?": /memory. Today /context all is the better check, because /memory
    also lists places where you have no file yet.

EXAM TRAP
  "The new teammate's Claude ignores our standards." The standards are in somebody's user-level file, which git
  never shares. Move them to the project's CLAUDE.md. Don't fix it by copying the file to each laptop.

RUN
  python 01_claude_md/run.py     reads the sample files beside it. It never calls Claude, so there is no --live.
  To see the real thing: cd 01_claude_md/project, start claude, type /context all
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config_reader import tokens  # noqa: E402 - found through the line above

HERE = Path(__file__).resolve().parent
PROJECT = HERE / "project"
PRIYA, TOM = HERE / "home", HERE / "home-of-tom"  # Tom has no user-level file, so that folder doesn't exist
MAX_HOPS = 4  # an import can import again, up to four hops deep
IMPORT = re.compile(r"(?:^|(?<=\s))@((?:\\ |[^\s\\])+)", re.M)


def visible_text(path: Path) -> str:
    """The file as Claude gets it: block HTML comments are for people and are removed."""
    return re.sub(r"^<!--.*?-->\n?", "", path.read_text(encoding="utf-8"), flags=re.S | re.M)


def size(files: list[Path]) -> int:
    return tokens("".join(visible_text(f) for f in files))


def show(step: int, label: str, path: Path) -> None:
    print(f"[{step}] {label:<9}{path.relative_to(HERE).as_posix()}")


def with_imports(path: Path, hops: int = 0) -> list[Path]:
    """The file and everything it imports. A path in a code span or a fenced block is only text."""
    body = re.sub(r"```.*?```|`[^`\n]*`", "", visible_text(path), flags=re.S)
    found = [path]

    # Step 3: Follow each @path. It is relative to the file that contains it, not to where you started
    # claude. Imports load at launch with the file, so they tidy it up but don't make the context smaller.
    for target in IMPORT.findall(body) if hops < MAX_HOPS else []:
        imported = (path.parent / Path(target.replace("\\ ", " ")).expanduser()).resolve()
        show(3, f"  hop {hops + 1}", imported)
        found += with_imports(imported, hops + 1)
    return found


def load_at_launch(home: Path, project: Path, fresh_clone: bool = False) -> list[Path]:
    """What is in context before the first message, broadest level first. Real Claude Code starts with the
    company's managed CLAUDE.md, if there is one, and also reads the folders above the project."""
    loaded: list[Path] = []

    # Step 1: The user level comes first. It applies to all your projects and exists only on your machine.
    user_file = home / ".claude" / "CLAUDE.md"
    if user_file.is_file():
        show(1, "user", user_file)
        loaded += with_imports(user_file)

    # Step 2: Then the project level. It is in git, so everyone who clones the repository has it. It is added
    # to the user level. If two files disagree, nothing decides for Claude, so keep them consistent.
    for shared in (project / "CLAUDE.md", project / ".claude" / "CLAUDE.md"):
        if shared.is_file():
            show(2, "project", shared)
            loaded += with_imports(shared)

    # Step 4: CLAUDE.local.md comes after CLAUDE.md in the same folder: your own notes about this one project.
    # You list it in .gitignore, so a fresh clone doesn't have it.
    local = project / "CLAUDE.local.md"
    if local.is_file() and not fresh_clone:
        show(4, "local", local)
        loaded += with_imports(local)
    return loaded


def load_for_file(project: Path, opened: str) -> list[Path]:
    # Step 5: A CLAUDE.md in a subfolder waits until Claude reads or edits a file in that folder. Rules for
    # one package cost nothing while Claude works somewhere else.
    folders = [project / p for p in reversed(Path(opened).parents) if p != Path(".")]
    found = [f / name for f in folders for name in ("CLAUDE.md", "CLAUDE.local.md") if (f / name).is_file()]
    for path in found:
        show(5, "folder", path)
    return found


def rules(files: list[Path]) -> list[str]:
    return [line for f in files for line in visible_text(f).splitlines() if line.startswith("- ")]


def main() -> None:
    print("Priya starts claude in project/")
    priya = load_at_launch(PRIYA, PROJECT)
    written = [f for f in priya if f.parent.name != "docs"]
    print(f"      {len(priya)} files, about {size(priya)} tokens before her first message")
    print(f"      ({size(priya) - size(written)} of them come from the imports)")

    print("\nClaude opens api/orders.ts")
    load_for_file(PROJECT, "api/orders.ts")

    print("\nTom joins, clones the repository and starts claude")
    tom = load_at_launch(TOM, PROJECT, fresh_clone=True)

    # Step 6: Compare what each person gets. A rule that only Priya has is either her own taste (fine) or a
    # team standard in the wrong file. A script can't tell which, so it prints them for a person to decide.
    print("\n[6] Tom's Claude never sees these rules:")
    for rule in (r for r in rules(priya) if r not in rules(tom)):
        print(f"      {rule}")


if __name__ == "__main__":
    main()
