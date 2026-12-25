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


#   Good practice: tie write-guard hooks to every tool that can write files, and leave out tools like Bash that could write around them.

#   Bad practice: giving the guarded agent Bash too: a shell command can write files, and hooks tied to Write|Edit never see it.

# guarded(): builds the hooks that guard every Write and Edit of the agent.
#   def guarded(...)  makes a function with this name; main() and
#                     tests/test_boilerplate.py run it
#   ws: CodingTools   input: the agent's throwaway copy of legacy/depot/
#   log=quiet         where the hooks' notes go; quiet writes them nowhere
#   -> Hooks          returns the hooks, for the agent's loop to call
def guarded(ws: CodingTools, log=quiet) -> Hooks:
    # Step 1:

    # We make one WriteGuard for the copy's folder (ws.root); it holds the rules for this run and writes its notes with log.
    guard = WriteGuard(ws.root, log)

    # Hooks(matcher, before, after) ties guard.before_tool to PreToolUse and guard.after_tool to PostToolUse, only for "Write|Edit"; use_tool(name, args, functions, hooks) calls them.
    #   matcher="Write|Edit"      the tools the hooks watch, as in the SDK
    #   before=guard.before_tool  runs before the tool, and may refuse it
    #   after=guard.after_tool    runs after the tool, and checks the file
    hooks = Hooks(matcher="Write|Edit", before=guard.before_tool, after=guard.after_tool)

    # We log which tools the hooks watch (hooks.matcher), and that Bash is left out.
    log(f"[1] hooks on {hooks.matcher}: PreToolUse, PostToolUse; no Bash")

    # We return the hooks, so the agent's loop can run them around each Write and Edit.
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


#   Good practice: check what an agent actually changed on disk, not what its final answer says, because the answer is only the agent's own words about the work.

#   Bad practice: taking "run.py was left alone" as proof: the agent can report its own work wrongly, and only comparing the folder with the original shows the truth.

# report(): prints what the agent really did to the copy, from the files on disk.
#   def report(...)  makes a function with this name; main() runs it
#                    once the agent has answered
#   ws: CodingTools  input: the copy the agent worked on
#   say=print        input: prints the [6] line with its explanation
#   -> None          returns nothing: it prints
def report(ws: CodingTools, say=print) -> None:
    # Step 6:

    # ws.changes() compares the copy with the original legacy/depot/: changed lists the old files that differ, added the new files.
    #   changed, added = ...  fills two names from the pair it returns
    changed, added = ws.changes()

    # We count the files that changed with len(): 0 in this run.
    changed_count = len(changed)

    # We list every file of the copy as it is now, with ws.files().
    all_files = ws.files()

    # The old files are all the files minus the added ones: 11 - 1 = 10 in this run.
    old_count = len(all_files) - len(added)

    # We say how many existing files changed, out of the old ones: "[6] existing files changed: 0 of 10".
    say(f"\n[6] existing files changed: {changed_count} of {old_count}")

    # We print the added files, joined with commas, or "nothing" when the list is empty.
    #   ", ".join(added)  the names with commas: "shop/return_labels.py"
    #   ... or 'nothing'  gives 'nothing' when that text is empty
    print(f"    added: {', '.join(added) or 'nothing'}")

    # We go through the added files one at a time.
    for name in added:
        # We read the added file's text from the copy with ws.text(name).
        source = ws.text(name)

        # problems_in(source) runs the house rules over that text once more and gives back the problems left.
        problems = problems_in(source)

        # We print the file and how many problems are left: "shop/return_labels.py: 0 problem(s) left".
        print(f"    {name}: {len(problems)} problem(s) left")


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
