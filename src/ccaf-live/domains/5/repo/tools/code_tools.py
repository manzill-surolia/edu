"""The tools for a code base: look around, save a finding, send an explorer.

CodeFolder can only read.
  - No tool here changes the code.
  - None reads a file outside its folder.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from tools.bank_tools import fail, tool

MOST_HITS = 40  # lines of one search

LOOK = [
    tool("list_files", "List the Python files with their size. Use it once to see what there is.",
         folder="A folder such as orders, or . for everything"),
    tool("search_code", "Find every line that has these exact characters, with its file. Use it to find out which files matter, "
         "before you read one.", words="Such as a function's name", folder="A folder such as orders, or . for everything"),
    tool("read_file", "Read one whole file.", file="As list_files names it, such as orders/intake.py"),
]
SAVE = tool("save_finding", "Write one finding into the notes that every later question starts with. Use it as soon as a file shows "
            "something that helps to answer the question, before you read on.", file="The file that shows it",
            where="The function, class or constant in that file", quote="One line of the file, copied exactly",
            finding="What this code does, in one short sentence")
# The coordinator's only tool: spawning subagents to investigate specific questions, so it keeps the high-level coordination.
#   tool("explore", ...)    makes the tool's definition, a dict;
#                           in Claude Code, the built-in Explore subagent
#                           does this job
#   "Send an explorer ..."  the description: what the tool does, what the
#                           explorer gets, and what comes back
#   question="One ..."      the tool's one input, a text, and what to
#                           put in it
#   EXPLORE = ...           Exploration.ask() gives it as tools=[EXPLORE],
#                           so the coordinator never reads code itself
EXPLORE = tool("explore", "Send an explorer into the code with one question. It gets the notes and your question, nothing else. "
               "Returns its answer and the findings it has saved.", question="One narrow question, with the names you know already")


def as_it_is(text: str) -> dict:
    """A result without JSON around it: code is easier to read and to quote that way."""
    return {"content": [{"type": "text", "text": text}], "isError": False}


def missing(definition: dict, args: dict) -> str:
    """The first input that isn't there, or ''."""
    return next((f"{field} is missing" for field in definition["input_schema"]["required"]
                 if not isinstance(args.get(field), str) or not args[field].strip()), "")


class CodeFolder:
    """A code base on disk, to look at only."""

    def __init__(self, root: Path):
        self.root = Path(root).resolve()

    def files(self, folder: str = ".") -> list[str]:
        """The Python files in this folder and below it, as paths from the root."""
        start = self.path(folder)
        found = (path for path in start.rglob("*.py") if path.name != "__init__.py" and "__pycache__" not in path.parts
                 and self.root in path.resolve().parents)  # no link to a file outside
        return sorted(path.relative_to(self.root).as_posix() for path in found)

    def path(self, name: str) -> Path:
        full = (self.root / name.strip()).resolve()
        if full != self.root and self.root not in full.parents:
            raise ValueError(f"{name} is outside the code base")
        return full

    def name_of(self, name: str) -> str:
        """One name for one file, also for ./orders/intake.py."""
        full = self.path(name)
        if not full.is_file() or full.suffix != ".py":
            raise ValueError(f"there is no Python file {name}")
        return full.relative_to(self.root).as_posix()

    def text(self, name: str) -> str:
        return (self.root / self.name_of(name)).read_text(encoding="utf-8", errors="replace")

    def version(self, name: str) -> str:
        """A fingerprint of the file as it is now. '' when it is gone."""
        try:
            return hashlib.sha256(self.text(name).encode()).hexdigest()[:12]
        except ValueError:
            return ""

    def search(self, words: str, folder: str) -> list[str]:
        return [f"{name}: {line.strip()}" for name in self.files(folder) for line in self.text(name).splitlines() if words in line]

    def call_tool(self, name: str, args: dict) -> dict:
        definition = next((t for t in LOOK if t["name"] == name), None)
        if definition is None:
            return fail(f"there is no tool {name}")
        if wrong := missing(definition, args):
            return fail(wrong)
        try:
            if name == "read_file":
                text = self.text(args["file"])
                return as_it_is(text if text.strip() else "(this file is empty)")
            if not self.path(args["folder"]).is_dir():
                return fail(f"there is no folder {args['folder']}")
            if name == "list_files":
                return as_it_is("\n".join(f"{file}, {len(self.text(file))} characters" for file in self.files(args["folder"])) or "no Python files")
            hits = self.search(args["words"], args["folder"])
            left_out = [f"({len(hits) - MOST_HITS} more lines are left out. Search for longer words)"] if len(hits) > MOST_HITS else []
            return as_it_is("\n".join(hits[:MOST_HITS] + left_out) or "no line has these characters")
        except ValueError as no:
            return fail(str(no))
