"""
The tools Claude works with: Glob, Grep and Read to look, Write to change a file, present_plan to show a plan.

The first four have the names of Claude Code's own tools, but they are small copies. They work on the shop's files as a
dict in memory, so a run never changes src/ on your disk. present_plan stands in for Claude Code's ExitPlanMode. There
the plan is a Markdown file; here it is data, so that checks/plan_check.py can check it.
"""

from __future__ import annotations

import re
from fnmatch import fnmatchcase

TEXT, TEXTS = {"type": "string"}, {"type": "array", "items": {"type": "string"}}


def tool(name: str, description: str, **fields: dict) -> dict:
    return {"name": name, "description": description, "input_schema": {
        "type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}}


PHASE = {"type": "object", "required": ["name", "files", "tests"], "additionalProperties": False, "properties": {
    "name": {"type": "string", "description": "A few words: what moves in this phase"},
    "files": {**TEXTS, "description": "Every file this phase changes, as a path. No test files"},
    "tests": {**TEXTS, "description": "The .test.js files that have to pass after this phase"}}}
TOOLS = [
    tool("Glob", "Lists the files whose path matches a pattern, one per line.",
         pattern={**TEXT, "description": "* stands for any text, folders too: src/*.test.js"}),
    tool("Grep", "Searches every file for a regular expression. Returns path:line: text for each hit.",
         pattern={**TEXT, "description": "A regular expression, for one line of code"}),
    tool("Read", "Returns one file.", file_path={**TEXT, "description": "The path from the project's folder: src/app.js"}),
    tool("Write", "Replaces one file with new content, or makes a new one. Blocked in plan mode.",
         file_path={**TEXT, "description": "A path under src/ that ends in .js, or package.json"},
         content={**TEXT, "description": "The whole file"}),
    tool("present_plan", "Shows your plan to the person who decides. Use it in plan mode, when you know enough. Nothing can be "
         "changed before it is approved. If it isn't, read the answer and present a better plan.",
         approach={"type": "string", "enum": ["wrap", "replace"], "description": "Keep Express inside a wrapper, or replace it"},
         why={**TEXT, "description": "One or two sentences with what you found in the code"},
         decisions={**TEXTS, "description": "What was open and how you decided it, one sentence each"},
         phases={"type": "array", "items": PHASE, "description": "In the order of the work. A file can change in several phases"},
         before={**TEXT, "description": "One route as it is now"},
         after={**TEXT, "description": "The same route after the move: the pattern for the others"}) | {"strict": True},
]


def can_write(name: str) -> bool:
    return name == "package.json" or (name.startswith("src/") and name.endswith(".js") and ".." not in name.split("/"))


def run_tool(shop: dict[str, str], name: str, args: object) -> tuple[str, bool]:
    """(what the tool returns, did it go wrong?). A bad input is an error that Claude can read, never a crash."""
    wanted = {t["name"]: t["input_schema"]["required"] for t in TOOLS if t["name"] != "present_plan"}.get(name)
    if wanted is None:
        return f"There is no tool {name} here.", True
    values = [args.get(field) if isinstance(args, dict) else None for field in wanted]
    if not all(isinstance(v, str) and v.strip() for v in values):
        return f"{name} needs {' and '.join(wanted)}: texts that aren't empty.", True
    first = values[0].strip().removeprefix("./")
    if name == "Glob":
        return "\n".join(f for f in sorted(shop) if fnmatchcase(f, first.replace("**/", "*"))) or "no files", False
    if name == "Read":
        return (shop[first], False) if first in shop else (f"There is no file {first}. Use Glob to see the files.", True)
    if name == "Write":
        if not can_write(first):
            return f"{first} is not a file of the shop's code: src/**/*.js or package.json.", True
        shop[first] = values[1]
        return f"{first} is written.", False
    try:
        pattern = re.compile(values[0])
    except re.error as problem:
        return f"This is not a regular expression: {problem}", True
    hits = []
    # Go through the files in name order, and their lines numbered from 1 by enumerate(); keep each line pattern.search() finds.
    for file, text in sorted(shop.items()):
        for n, line in enumerate(text.splitlines(), 1):
            if pattern.search(line):
                hits.append(f"{file}:{n}: {line.strip()}")
    return "\n".join(hits) or "no hits", False
