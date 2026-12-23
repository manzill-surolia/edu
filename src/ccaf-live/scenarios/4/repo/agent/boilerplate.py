"""
S4.6 · A boilerplate agent that hooks keep in bounds
Domain 1 · Agentic Architecture & Orchestration (27%)

WHAT THE EXAM TESTS
  - A PreToolUse hook runs before the tool and can refuse the call. The
    reason you give goes to Claude.
  - A PostToolUse hook runs after the tool. It can't undo the call. It
    can change the result before Claude reads it, such as one date
    format (S1.5), or send Claude something to fix, as here.
  - A line in the prompt is followed most of the time. Hooks and
    permission rules are code, so they hold every time.
  - Three places for a rule: CLAUDE.md for a preference, a permission
    rule in the settings for a prohibition, a hook for something that
    must run every time.
  - A skill in .claude/skills/<name>/SKILL.md is also a slash command:
    /new-module and the words for the blanks. $ARGUMENTS holds those
    words; argument-hint shows which ones to type. In Claude Code these
    hooks don't run: the deny rule Edit(./legacy/**) keeps Edit and
    Write out of Depot.

KEY IDEAS
  - A refusal that names the allowed route keeps the agent useful: here
    it hands the change to run.py to a person, as a snippet.
  - Why a hook and not a deny rule: "no existing file" depends on what
    is on disk, and the refusal has to say what to do instead. A fixed
    path needs only a deny rule, such as Edit(./legacy/**) in
    .claude/settings.json.
  - Distractor: "protect the files with a PostToolUse hook". Wrong: by
    the time it runs, the old file is already overwritten.
  - Distractor: "write 'never change existing files' in the system
    prompt". Wrong for a rule without exceptions: it makes a mistake
    rare, not impossible.
  - Distractor: "give the agent Bash as well, the hook on Write|Edit
    covers it". Wrong: a shell command can write files too, and that
    matcher never sees it.

RUN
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


def request(**blanks: str) -> str:
    """The task for one new module: the team's template, filled in. A blank without a value is an error."""
    # The <!-- --> note at the top of the template is for people. Cut it off first, so it never reaches Claude
    # and a $word in it is not taken for a blank.
    text = re.sub(r"\A\s*<!--.*?-->", "", TEMPLATE.read_text(encoding="utf-8"), count=1, flags=re.S)
    return Template(text).substitute(blanks).strip()


def guarded(ws: CodingTools, log=quiet) -> Hooks:
    # Step 1: Tie each hook to its event and to the tools that write files. The agent gets no Bash: a shell
    # command can write files too, and this matcher would never see it.
    guard = WriteGuard(ws.root, log)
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
    # Step 6: Compare the folder with the original. This is the promise the hook makes: files were added,
    # and nothing that existed is different.
    changed, added = ws.changes()
    say(f"\n[6] existing files changed: {len(changed)} of {len(ws.files()) - len(added)}")
    print(f"    added: {', '.join(added) or 'nothing'}")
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
