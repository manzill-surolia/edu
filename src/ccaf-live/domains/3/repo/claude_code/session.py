"""
D3.1 · One Claude Code session: which instruction files are in its context, and why

It works out from the files what Claude Code loads, by the memory docs (https://code.claude.com/docs/en/memory). It
calls neither Claude nor Claude Code. Each file it loads is one event with the fields that Claude Code gives to an
InstructionsLoaded hook. What the model leaves out is in this folder's README.
"""

from __future__ import annotations

from collections.abc import Callable

from claude_code.files import imports, is_rule, lines_of, rule_paths
from claude_code.globs import fits, outside, project_path

MAX_HOPS = 4  # an imported file can import again, up to four hops deep


class Session:
    """`claude`, started in the project's folder on one laptop. `disk` is what that laptop has: {path: text}."""

    def __init__(self, disk: dict[str, str], on_load: Callable[[dict], None] = lambda event: None):
        self.disk = disk
        self.on_load = on_load  # stands for an InstructionsLoaded hook: it can watch, not stop anything
        self.loaded: list[dict] = []
        self.not_there: list[str] = []  # imports that lead to no file on this laptop
        self.start()

    def start(self) -> None:
        """What is in context before the first message, broadest level first. The files add up: none replaces another."""
        # Step 1: The user level comes first: the CLAUDE.md in the home folder of whoever started claude. It holds
        # for all their projects, and it is on that one laptop. Git never sees it, so nobody else has it.
        self.load("~/.claude/CLAUDE.md", "User", "session_start")
        self.load_rules("~/.claude/rules/", "User")

        # Step 2: The project level comes next. It can be in either of two places, and both load. These files are in
        # git, so everybody who clones the repository has them, on the first day and with no set-up.
        for name in ("CLAUDE.md", ".claude/CLAUDE.md"):
            self.load(name, "Project", "session_start")
        self.load_rules(".claude/rules/", "Project")
        self.load("CLAUDE.local.md", "Local", "session_start")  # your own notes on this project; .gitignore names it

    def open_file(self, path: str) -> list[dict]:
        """Claude reads, writes or edits a file of the project. Returns what this brings into context."""
        path, before = project_path(path), len(self.loaded)
        if outside(path):
            return []  # neither the folder files nor the rules of this project are about it

        # Step 3: The folder level waits. The CLAUDE.md of a folder loads when Claude works with a file in that folder
        # or below it, and it says nothing about files anywhere else.
        for folder in folders_above(path):
            for leaf, level in (("CLAUDE.md", "Project"), ("CLAUDE.local.md", "Local")):
                if f"{folder}/{leaf}" != path:  # it loads when Claude works with another file of the folder
                    self.load(f"{folder}/{leaf}", level, "nested_traversal", trigger_file_path=path)

        for name in sorted(filter(is_rule, self.disk)):
            globs = rule_paths(self.disk[name])
            if fits(globs, path):
                self.load(name, "User" if name.startswith("~") else "Project", "path_glob_match", trigger_file_path=path, globs=globs)
        return self.loaded[before:]

    def load_rules(self, folder: str, level: str) -> None:
        """A rule without paths loads at launch, like a CLAUDE.md. One with paths waits for a matching file."""
        for name in sorted(n for n in self.disk if n.startswith(folder) and not rule_paths(self.disk[n])):
            self.load(name, level, "session_start")

    def load(self, name: str, level: str, reason: str, hops: int = 0, **more) -> None:
        if name not in self.disk or name in self.names():
            return
        event = {"file_path": name, "memory_type": level, "load_reason": reason, **more}
        self.loaded.append(event)
        self.on_load(event)
        if is_rule(name) or hops == MAX_HOPS:
            return
        on = {k: v for k, v in more.items() if k == "trigger_file_path"}
        for target in imports(name, self.disk[name]):  # an import loads together with the file that names it
            if target not in self.disk:
                self.not_there.append(target)
            self.load(target, level, "include", hops + 1, **on, parent_file_path=name)

    def names(self) -> list[str]:
        return [event["file_path"] for event in self.loaded]

    def lines(self) -> set[str]:
        """Every line of instructions in context, without its list mark."""
        return set().union(*(lines_of(name, self.disk[name]) for name in self.names()))


def folders_above(path: str) -> list[str]:
    """The folders on the way to a file, from the top down, without the project's own folder."""
    parts = path.split("/")[:-1]
    return ["/".join(parts[:i]) for i in range(1, len(parts) + 1)]
