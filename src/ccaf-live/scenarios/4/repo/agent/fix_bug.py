"""
S4.1 · The right tool for each job, and what to do when Edit refuses
Domain 2 · Tool Design & MCP Integration (18%)

WHAT THE EXAM TESTS
  - Grep searches inside files. Glob finds files by name. Read loads one
    whole file.
  - Edit swaps an exact piece of text that must occur once. Write
    replaces a whole file. Bash is for running things: tests, builds,
    git.
  - Edit fails because the text isn't unique: the exam guide's fallback
    is Read + Write. Read the whole file, then Write it back with the
    change.
  - In daily work, first try Edit again with more of the lines around
    it, as here: it is the smaller change. Read + Write is for when no
    unique text exists.

KEY IDEAS
  - The question picks the tool: "where is this used?" is Grep, "is
    there a file called ...?" is Glob, "does it work?" is Bash.
  - Distractor: "set replace_all to get past the uniqueness error".
    Wrong here: it changes every match, and the other match is the
    normal shipping price, which is correct.
  - Distractor: "use Glob to find the code that prices returns". Wrong:
    Glob matches file names and never looks inside a file.
  - Good to know: on macOS, Linux and WSL, Claude Code leaves Glob and
    Grep out by default and searches with find and grep through Bash.
    Name them in the Agent SDK's `tools` or `allowed_tools` to get them
    back.

RUN
  python -m agent.fix_bug          scripted replies, no key needed
  python -m agent.fix_bug --live   real Claude, with the key in .env

The six tools, and the steps of this page, are in agent/coding_tools.py.
"""

from __future__ import annotations

import difflib

from agent.coding_tools import CodingTools
from agent.console import show, wrapped
from agent.loop import run_agent

SYSTEM = """You fix small bugs in a codebase you have not seen before.
- Find code by its content with Grep and files by their name with Glob. Read only the files you need.
- Change code with Edit. If it says the text matches more than once, add surrounding lines so it matches
  once. Use replace_all only when every match should change. If no unique text exists, Read the whole file
  and Write it back with the change.
- Finish by running the tests with Bash. Then answer in two sentences."""


def fix_bug(client, ws: CodingTools, task: str, on_call=None) -> str:
    """Let the agent work on the copy, with all six tools."""
    definitions, functions = ws.toolbox("Grep", "Glob", "Read", "Edit", "Write", "Bash")
    return run_agent(client, [{"role": "user", "content": task}], SYSTEM, definitions, functions, on_call=on_call)


def lines_changed(ws: CodingTools) -> list[str]:
    """The lines that differ from the original code: the evidence, whatever the answer claims."""
    changed, added = ws.changes()
    lines = []
    for name in changed + added:
        before = (ws.source / name).read_text(encoding="utf-8").splitlines() if name in changed else []
        diff = difflib.unified_diff(before, ws.text(name).splitlines(), n=0, lineterm="")
        lines += [f"{name}: {line}" for line in diff if line[:1] in "+-" and line[:3] not in ("+++", "---")]
    return lines


def step_of(name: str, output: str) -> int:
    """The step of this page's flow that a call belongs to, whatever order Claude works in."""
    if name == "Edit":
        return 4 if output.startswith("Error") else 5
    return {"Grep": 1, "Glob": 2, "Read": 3, "Write": 5, "Bash": 6}.get(name, 0)


def main() -> None:
    from claude_env import get_client
    from demo.fix_bug_replies import SCRIPT, TASK
    from explain import explained

    say = explained({
        1: "You know a word in the code, but not where it is. Grep is the tool for that: it searches inside files.",
        2: "A question about names, such as 'is there a test file?', is for Glob. It never looks inside a file.",
        3: "An edit needs the exact text and the lines around it. A list of matches can't show those, so Read the file.",
        4: "Edit needs a text that occurs exactly once. If not, it changes nothing: it won't guess which place you meant.",
        5: "Lines around the change make the text unique. If nothing does, Read the whole file and Write it back changed.",
        6: "Running the tests is Bash's job. No other tool here can show whether the fix works.",
    })

    ws = CodingTools()
    print(wrapped(TASK, "task: ") + "\n")
    answer = fix_bug(get_client(SCRIPT), ws, TASK,
                     on_call=lambda n, name, args, out: show(name, args, out, f"[{step_of(name, out)}]", limit=17, say=say))
    print("\n" + wrapped(answer, "answer: "))
    print("\nlines changed:")
    print("\n".join(f"  {line}" for line in lines_changed(ws)) or "  none")


if __name__ == "__main__":
    main()
