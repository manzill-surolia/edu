"""
Write one new Depot module, with hooks that keep the agent in bounds.

The request comes from the team's template, templates/new_module.md.
  - hooks/write_guard.py runs before and after every Write and Edit.
  - At the end, the folder is compared with the original.

Run:
  python -m agent.boilerplate          scripted replies, no key needed
  python -m agent.boilerplate --live   real Agent SDK agent, same hooks
"""

from __future__ import annotations

import re
from pathlib import Path
from string import Template

from agent.coding_tools import CodingTools
from agent.console import quiet, wrapped
from agent.loop import Hooks, run_agent
from claude_env import LIVE, get_client
from hooks.house_rules import problems_in
from hooks.write_guard import WriteGuard

SYSTEM = "You write boilerplate for the Depot codebase, following the pattern of the existing modules. Be brief."
TEMPLATE = Path(__file__).resolve().parents[1] / "templates" / "new_module.md"
TOOLS = ["Read", "Grep", "Glob", "Write", "Edit"]


# Turns the team's template into the task for one more module: only its blanks change, which is
# how the team uses the agent to automate repetitive tasks. Called as request(**BLANKS) in main().
# In Claude Code the same job is the skill: /new-module shop/return_labels.py ... (SKILL.md).
def request(**blanks: str) -> str:
    """The task for one new module: the team's template, filled in. A blank without a value is an error."""
    # The <!-- --> note at the top of the template is for people. Cut it off
    # first, so it never reaches Claude and no $word in it is taken for a blank.
    text = re.sub(r"\A\s*<!--.*?-->", "", TEMPLATE.read_text(encoding="utf-8"), count=1, flags=re.S)
    return Template(text).substitute(blanks).strip()


def guarded(ws: CodingTools, log=quiet) -> Hooks:
    # Step 1: Generate boilerplate code with hooks for tool call interception, on the tools that write files.
    #
    #   The agent writes a new module from the team's template, and it may touch nothing else in Depot. A hook is our own code that runs around a tool call, but only around the tools it is tied to, so the agent gets no Bash: a shell command could write files these hooks never see.
    #
    #   Good practice: tie write-guard hooks to every tool that can write files, and leave out tools like Bash that could write around them.
    #   Bad practice: giving the guarded agent Bash too: a shell command can write files, and hooks tied to Write|Edit never see it.
    #
    #   So both hooks are tied to Write and Edit, the two tools that write files: guarded(ws, log).
    # WriteGuard(root, log) holds the rules for this run, on the copy made by CodingTools.
    guard = WriteGuard(ws.root, log)
    # Hooks(matcher, before, after) ties before_tool to PreToolUse and after_tool to PostToolUse, only for "Write|Edit"; use_tool(name, args, functions, hooks) calls them.
    hooks = Hooks(matcher="Write|Edit", before=guard.before_tool, after=guard.after_tool)
    log(f"[1] hooks on {hooks.matcher}: PreToolUse, PostToolUse; no Bash")
    return hooks


def write_module(client, ws: CodingTools, task: str, hooks: Hooks) -> str:
    """The agent on this project's own loop."""
    definitions, functions = ws.toolbox(*TOOLS)
    return run_agent(client, [{"role": "user", "content": task}], SYSTEM, definitions, functions, hooks=hooks)


def write_module_sdk(ws: CodingTools, task: str, hooks: Hooks) -> str:
    """The same agent on the Agent SDK, with the same hooks around the real Write and Edit."""
    from agent.sdk_agent import ask

    return ask(task, hooks=hooks, cwd=ws.root, system_prompt=SYSTEM, max_turns=20,
               tools=TOOLS, allowed_tools=["Read", "Grep", "Glob"], permission_mode="acceptEdits")


def report(ws: CodingTools, say=print) -> None:
    # Step 6: Compare the folder with the original: the proof of guaranteed compliance, whatever the answer claims.
    #
    #   The answer says shop/return_labels.py is ready and run.py was left alone, but an answer is only words. The folder itself shows whether files were only added and every old file is still the same.
    #
    #   Good practice: check what an agent actually changed on disk, not what its final answer says, because the answer is only Claude's own words about the work.
    #   Bad practice: taking "run.py was left alone" as proof: Claude can report its own work wrongly, and only comparing the folder with the original shows the truth.
    #
    #   So the run ends by comparing the copy with legacy/depot/, and checking each new file once more: report(ws, say).
    # ws.changes() gives the old files whose text differs now, and the files that are new.
    changed, added = ws.changes()
    say(f"\n[6] existing files changed: {len(changed)} of {len(ws.files()) - len(added)}")
    print(f"    added: {', '.join(added) or 'nothing'}")
    # problems_in(source) runs the house rules over each new file, to show that none are left.
    for name in added:
        print(f"    {name}: {len(problems_in(ws.text(name)))} problem(s) left")


def main() -> None:
    from demo.boilerplate_replies import BLANKS, SCRIPT
    from explain import explained

    say = explained({
        1: "A hook is your own code around a tool call. Bash is left out: it could write files that these hooks never see.",
        2: "PreToolUse runs before the tool, so it can still say no. New .py files in shop/ and files the agent made may pass.",
        3: "Claude reads the refusal as the tool's result. It says what to do instead, because a bare 'no' invites another try.",
        4: "PostToolUse runs after the write and checks the file on disk. Copying an old module can copy its bad habits.",
        5: "This hook can't undo the write. It sends the problems back with the result, so Claude can fix them in the next round.",
        6: "Look at the folder, not at the answer: were files only added, and is every old file still the same?",
    })

    ws, task = CodingTools(), request(**BLANKS)
    print(wrapped(task, "task: ") + "\n")
    hooks = guarded(ws, log=say)
    answer = write_module_sdk(ws, task, hooks) if LIVE else write_module(get_client(SCRIPT), ws, task, hooks)
    print("\n" + wrapped(answer, "answer: "))
    report(ws, say)


if __name__ == "__main__":
    main()
