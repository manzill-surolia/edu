"""
One Claude Code session: which instruction files are in context, and why.

It works out from the files what Claude Code loads.
  - By the memory docs: https://code.claude.com/docs/en/memory
  - It calls neither Claude nor Claude Code.
  - Each loaded file is one event, with the fields of an
    InstructionsLoaded hook.
  - What the model leaves out is in this folder's README.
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
        # Step 1: Load the CLAUDE.md configuration hierarchy from the top: user-level (~/.claude/CLAUDE.md) first.
        #
        #   Nadia keeps her own habits in ~/.claude/CLAUDE.md, for example "Explain a change in two sentences at most". That file is in her home folder, outside the repository, so it is meant to apply only to that user: git never sees it, so it is not shared with teammates via version control, and Sam's new laptop has no such file at all.
        #
        #   Good practice: keep only your personal habits in ~/.claude/CLAUDE.md: it is on your machine alone, and Claude Code loads it in every project you open.
        #   Bad practice: putting team standards in your ~/.claude/CLAUDE.md: your Claude follows them, a new teammate's Claude never sees them, and nobody notices the gap.
        #
        #   So a session starts with the user level of whoever typed claude, and each level below adds to it (none replaces another): Session.start() calls self.load("~/.claude/CLAUDE.md", "User", "session_start").
        # load(name, level, reason) puts a file in context only if this laptop has it, so another person's home folder never comes in.
        self.load("~/.claude/CLAUDE.md", "User", "session_start")
        # load_rules("~/.claude/rules/", "User") adds the person's own rules that have no paths: they load at launch too.
        self.load_rules("~/.claude/rules/", "User")

        # Step 2: Load the project-level (.claude/CLAUDE.md or root CLAUDE.md) next: it comes with the clone.
        #
        #   The project level is a file inside the repository, so it is in git. Sam clones the shop on his first day and already has the same CLAUDE.md and .claude/CLAUDE.md as everybody else, with nothing to set up. A project needs only one of the two places; when both are there, both load.
        #
        #   Good practice: put the standards the whole team shares in the project's CLAUDE.md and commit it, so every clone's Claude Code loads the same instructions from day one.
        #   Bad practice: asking each new developer to write their own copy of the team's instructions: the copies drift apart, and some sessions start without them.
        #
        #   So after the user level the session loads both project files, then the project's rules that have no paths: Session.start() calls self.load(name, "Project", "session_start") for each.
        # Both places load, the root CLAUDE.md first; one doesn't replace the other.
        for name in ("CLAUDE.md", ".claude/CLAUDE.md"):
            self.load(name, "Project", "session_start")
        # load_rules(".claude/rules/", "Project") loads the team's rules without paths now; a rule with paths waits for a matching file.
        self.load_rules(".claude/rules/", "Project")
        # CLAUDE.local.md holds your own notes on this project; .gitignore names it, so it stays on your laptop.
        self.load("CLAUDE.local.md", "Local", "session_start")

    def open_file(self, path: str) -> list[dict]:
        """Claude reads, writes or edits a file of the project. Returns what this brings into context."""
        path, before = project_path(path), len(self.loaded)
        if outside(path):
            return []  # neither the folder files nor the rules of this project are about it

        # Step 3: Load the directory-level (subdirectory CLAUDE.md files) only when Claude works with a file in that folder.
        #
        #   A folder's CLAUDE.md is about that folder and the ones below it, and nothing else. In the old set-up, src/api/handlers/CLAUDE.md comes into context when Claude opens create_order.py in that folder, and src/api/webhooks/stock.py, one folder over, gets nothing from it.
        #
        #   Good practice: put instructions for one folder in that folder's CLAUDE.md, so Claude Code reads them only when it works on files there.
        #   Bad practice: expecting a folder's CLAUDE.md to guide work one folder over: it loads only for files in its own folder and below, so the other folder gets nothing.
        #
        #   So opening a file walks the folders on the way to it, from the top down, and loads the CLAUDE.md of each one: Session.open_file(path) does it, with folders_above(path).
        # folders_above(path) gives every folder from the top down to the file: src, then src/api, then src/api/handlers.
        for folder in folders_above(path):
            # Each folder can have a shared CLAUDE.md (Project) and a CLAUDE.local.md of your own (Local).
            for leaf, level in (("CLAUDE.md", "Project"), ("CLAUDE.local.md", "Local")):
                # It loads, with the reason "nested_traversal", when Claude works with any other file in that folder or below it.
                if f"{folder}/{leaf}" != path:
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
