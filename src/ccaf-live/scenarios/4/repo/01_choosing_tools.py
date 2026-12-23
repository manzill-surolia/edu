"""
S4.1 · The right tool for each job, and what to do when Edit refuses
Scenario 4 · Developer Productivity with Claude

WHAT THE EXAM TESTS
  - Glob finds files by name. Grep searches inside files. Read loads one whole file.
  - Edit swaps an exact piece of text that must occur once. Write replaces a whole file.
  - Bash is for running things: tests, builds, git.
  - Edit says the text isn't unique: send more surrounding lines. Only when no unique text exists, fall
    back to Read + Write.

EXAM TRAP
  Setting replace_all to get past the uniqueness error. It changes every match, and here the other match
  is the normal shipping price, which is correct.

GOOD TO KNOW
  On macOS, Linux and WSL Claude Code leaves Glob and Grep out by default and searches with find and grep
  through Bash. Name them in the Agent SDK's `tools` or `allowed_tools` to get them back.

RUN
  python 01_choosing_tools.py          scripted replies, no key needed
  python 01_choosing_tools.py --live   real Claude, with the key in your .env file
"""

from __future__ import annotations

import difflib

from claude_env import get_client, reply, text, tool_use
from codetools import BUILT_IN, LEGACY, Workspace, run_agent, say, show

SYSTEM = """You fix small bugs in a codebase you have not seen before.
- Find code by its content with Grep and files by their name with Glob. Read only the files you need.
- Change code with Edit. If it says the text matches more than once, add surrounding lines so it matches
  once. Use replace_all only when every match should change. Write is the last resort.
- Finish by running the tests with Bash. Then answer in two sentences."""

TASK = ("Customers sending back a heavy parcel (over 20 kg) pay 9 extra. It should be 4. "
        "The 9 extra for sending a heavy parcel is right.")

# The scripted run makes one call per round, so round 1 prints [1]. Every result below is real: the tools
# ran on a copy of legacy/. With --live Claude picks its own route, so the rounds can differ.
SCRIPT = [
    # Step 1: We know a word in the code, not where it is. That is a content search: Grep. Its default
    # output is only the file names, which keeps a broad search cheap.
    reply("tool_use", text("I'll find where returns are priced."),
          tool_use("t1", "Grep", {"pattern": "return_fee"})),

    # Step 2: "Is there a test file?" is a question about names, so Glob. It never opens a file.
    reply("tool_use", tool_use("t2", "Glob", {"pattern": "**/*test*.py"})),

    # Step 3: Read the one file that matters, not all ten. An edit needs the exact text and its
    # surroundings, and a list of matching lines doesn't show those.
    reply("tool_use", tool_use("t3", "Read", {"file_path": "shop/pricing.py"})),

    # Step 4: Too short. "fee += 9" is in both functions, so Edit refuses and changes nothing. That is
    # the tool protecting you: it won't guess which one you meant.
    reply("tool_use", tool_use("t4", "Edit", {"file_path": "shop/pricing.py",
                                              "old_string": "fee += 9", "new_string": "fee += 4"})),

    # Step 5: The same edit with the lines above it. "/ 2" occurs only in return_fee, so the text now
    # matches once and the shipping price is left alone.
    reply("tool_use", tool_use("t5", "Edit", {
        "file_path": "shop/pricing.py",
        "old_string": "fee = ZONES[zone] / 2\n    if weight > 20:\n        fee += 9",
        "new_string": "fee = ZONES[zone] / 2\n    if weight > 20:\n        fee += 4"})),

    # Step 6: Running something is Bash's job. No other tool here can tell you the fix works.
    reply("tool_use", tool_use("t6", "Bash", {"command": "python tests.py"})),

    reply("end_turn", text("Heavy returns now cost 4 extra instead of 9, changed in return_fee in "
                           "shop/pricing.py. Sending a heavy parcel still costs 9 extra, and all four tests pass.")),
]


def what_changed(ws: Workspace) -> list[str]:
    """The lines that differ from the original code: the evidence, whatever the answer claims."""
    changed = []
    for name in ws.files():
        original = LEGACY / name
        before = original.read_text(encoding="utf-8").splitlines() if original.is_file() else []
        diff = difflib.unified_diff(before, ws.text(name).splitlines(), n=0, lineterm="")
        changed += [f"{name}: {line}" for line in diff if line[:1] in "+-" and line[:3] not in ("+++", "---")]
    return changed


if __name__ == "__main__":
    ws = Workspace()
    tools = {name: getattr(ws, name) for name in BUILT_IN}
    say(TASK, "task: ")
    print()
    answer = run_agent(get_client(SCRIPT), [{"role": "user", "content": TASK}], SYSTEM, list(BUILT_IN.values()), tools,
                       on_call=lambda n, name, args, out: show(name, args, out, f"[{n}]", limit=17))
    print()
    say(answer, "answer: ")
    print("\nlines changed:")
    print("\n".join(f"  {line}" for line in what_changed(ws)) or "  none")
