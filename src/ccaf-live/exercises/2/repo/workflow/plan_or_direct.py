"""Plan mode or direct execution: three tasks, both ways.

Each ticket is done directly, then in plan mode with an approval.
  - Two questions choose the mode: how many files, how many approaches.
  - The run shows what planning bought for each task.

Run:
  python -m workflow.plan_or_direct          scripted replies on a copy
                                             of the app in memory, no
                                             key needed
  python -m workflow.plan_or_direct --live   real Claude Code does each
                                             task both ways (9 sessions,
                                             about $1 each)
"""

from __future__ import annotations

import json
import re
import textwrap

from checks.stand_in import agent_loop, project_files, run_tool
from checks.team import PROJECT, check

TICKETS = json.loads((PROJECT / "mcp_servers" / "tickets.json").read_text(encoding="utf-8"))

#   Good practice: before you hand the model a task, ask how many files it touches and whether it has more than one right answer; the two answers decide plan or direct.

#   Bad practice: handing every task over the same way: a one-line fix gets a needless plan, and a multi-file change goes ahead with no plan to catch a missed file.

# Step 1:

# We give each task its ticket, a regex for the code it touches (scope) and its valid approaches: PW-31 one file, one fix; PW-32 every file with moment, one way; PW-33 no file yet (None), two ways.
TASKS = {
    "bug fix": {"ticket": "PW-31", "scope": r"\+ 1;", "approaches": ["remove the + 1"]},
    "migration": {"ticket": "PW-32", "scope": r"\bmoment\b", "approaches": ["date-fns"]},
    "feature": {"ticket": "PW-33", "scope": None,
                "approaches": ["tell everyone, first to book gets it", "hold it for the first person for 24 hours"]},
}


def request(task: dict) -> str:
    return f"{task['ticket']}: {TICKETS[task['ticket']]}"


#   Good practice: use plan mode when a change spans several files or has several valid designs, and go direct for a one-file fix with one right answer.

#   Bad practice: going direct on a multi-file migration: in this scripted run the direct way left moment in 2 files that the plan listed.

# choose_mode(): picks "plan" or "direct" for a task, and says why.
#   def choose_mode(...)   makes a function with this name;
#                          main() calls it for each task
#   task: dict             input: one task of TASKS:
#                          {"ticket": "PW-32", ...}
#   files: dict[str, str]  input: the app's files, path -> text:
#                          "src/lib/nights.ts" -> its code
#   -> tuple[str, str]     returns the mode and the reason:
#                          ("plan", "4 files")
def choose_mode(task: dict, files: dict[str, str]) -> tuple[str, str]:
    # Step 2:

    # We start an empty list for the files that the task touches.
    touched = []

    # We go through the app's files one at a time: path is the file's name, body its text.
    for path, body in files.items():
        # If the task has a scope and re.search() finds it in the file's text, we add the file's path to touched; a task with no scope (None) touches none yet.
        #   task["scope"]         the regex, r"\+ 1;", or None
        #   re.search(..., body)  a match in the text, or None
        #   ... and ...           both true; no scope: no search
        if task["scope"] and re.search(task["scope"], body):
            touched.append(path)

    # If there is more than one valid approach, there is a decision to make, so we plan first, whatever the number of files.
    if len(task["approaches"]) > 1:
        return "plan", f"{len(task['approaches'])} valid approaches"

    # If the task touches more than one file, we plan first, so that the plan lists every file before any edit: "4 files".
    if len(touched) > 1:
        return "plan", f"{len(touched)} files"

    # Otherwise, one file or none and one approach, there is nothing to decide, so we go direct: "1 file, 1 approach".
    return "direct", f"{len(touched)} file, 1 approach"


# run(): plays one scripted session on a copy of the app's files, in plan mode or not, and says what it did.
#   def run(...)           makes a function with this name; main()
#                          and plan_then_build() call it
#   replies: list          input: the model's scripted replies, in order
#   files: dict[str, str]  input: the copy of the app's files it works on
#   messages: list         input: the conversation so far, the ticket first
#   planning: bool         input: True in plan mode, False to go direct
#   -> dict                returns what it did: {"edited": [...],
#                          "blocked": 1, "answer": "..."}
def run(replies: list, files: dict[str, str], messages: list, planning: bool) -> dict:
    # We start seen, a dict that records the files edited (none yet) and how many edits were blocked (0).
    seen = {"edited": [], "blocked": 0}

    #   Good practice: use Claude Code's plan mode (Shift+Tab) to explore before any change: Claude Code itself refuses edits until you approve, which a prompt can't promise.

    #   Bad practice: only writing 'plan first, don't edit yet' in the prompt: the model can still try an edit, as in the scripted bug fix, and a prompt alone would let it through.

    # use_tool(): handles one tool call of the session, and refuses every edit in plan mode.
    #   def use_tool(...)    makes a function inside run();
    #                        agent_loop() calls it for each
    #                        tool call of the model
    #   name: str            input: the tool's name: "Edit"
    #   args: dict           input: the tool's input:
    #                        {"file_path": "src/lib/nights.ts"}
    #   -> tuple[str, bool]  returns the tool's text, and
    #                        True when it went wrong
    def use_tool(name: str, args: dict) -> tuple[str, bool]:
        # Step 3:

        # If we are in plan mode (planning) and the call is an Edit or a Write, the code refuses it, whatever the prompt says.
        if planning and name in ("Edit", "Write"):
            # We count the refused call in seen["blocked"].
            seen["blocked"] += 1

            # We return the refusal, with True for went wrong.
            return f"Cannot write to {args['file_path']} while in plan mode.", True

        # run_tool(name, args, files) runs every other call, reads and searches included, on the copy of the app in memory.
        #   run_tool(...)        gives a pair: text, went wrong
        #   output, wrong = ...  fills two names from that pair
        output, wrong = run_tool(name, args, files)

        # An edit that went through is appended to seen["edited"], so the checks can see that none happened before the approval.
        if name in ("Edit", "Write") and not wrong:
            seen["edited"].append(args["file_path"])

        # We return the tool's text and whether it went wrong.
        return output, wrong

    # agent_loop(replies, messages, use_tool) plays the replies back and sends each tool call to use_tool; its closing answer goes in seen["answer"].
    seen["answer"] = agent_loop(replies, messages, use_tool)

    # We return what the session did.
    return seen


#   Good practice: approve or redirect the model's plan in the same conversation, so the build still has the files it found and the plan in context.

#   Bad practice: starting a fresh session to build with only 'do the migration': the model has lost what it explored and the plan, and repeats or skips the search.

# plan_then_build(): plans in plan mode, adds your reply, then builds in the same conversation.
#   def plan_then_build(...)  makes a function with this name;
#                             main() calls it for each task
#   ticket: str               input: the ticket's text:
#                             "PW-32: Replace moment with ..."
#   plan: list                input: the replies while it plans
#   build: list               input: the replies while it builds
#   approval: str             input: your reply to the plan: "Approved."
#   files: dict[str, str]     input: the copy of the app's files to work on
#   -> tuple[dict, dict]      returns what the planning run did,
#                             then what the build run did
def plan_then_build(ticket: str, plan: list, build: list, approval: str, files: dict[str, str]) -> tuple[dict, dict]:
    # Step 4:

    # The conversation starts with the ticket as the first user message.
    messages = [{"role": "user", "content": ticket}]

    # run(plan, files, messages, planning=True) explores and plans, with every edit refused.
    planned = run(plan, files, messages, planning=True)

    # Your reply is appended as the next message: the approval, or the option you chose.
    messages.append({"role": "user", "content": approval})

    # run(build, files, messages, planning=False) then builds, with the exploration and the plan still in messages.
    built = run(build, files, messages, planning=False)

    # We return both results: the planning run's, then the build run's.
    return planned, built


# main(): does each ticket directly and with a plan, prints each step with its note, then the PASS or FAIL lines.
#   def main()  makes a function with this name;
#               the end of this file runs it:
#               python -m workflow.plan_or_direct
#   -> None     returns nothing: it prints
def main() -> None:
    # We import the scripted replies (SCRIPTS) and the paths of three app files from demo.plan_replies; only main() needs them.
    from demo.plan_replies import API, NIGHTS, SCRIPTS, UI

    # We import explained(), which makes a print() that puts each step's note above its first line.
    from explain import explained

    # say() prints like print(), with the note for each step number above that step's first printed line.
    say = explained({
        1: "Plan mode or direct execution? The tickets tell you enough to choose before Claude makes the first edit.",
        2: "One file and one sensible approach: go direct. Several files or several valid approaches: plan first.",
        3: "Plan mode is enforced by code, not by the prompt: reading works, and edits are refused until you approve.",
        4: "You read the plan while changing your mind is still free. Your reply decides, and only then does Claude build.",
        5: "Compare both ways: a plan is worth it when it finds files you would miss or a choice you want to make yourself.",
    })

    # project_files() reads the app's files as they are now, by path.
    before = project_files()

    # For each task, we print its name and the ticket's text from request(task).
    #   for name, task in TASKS.items()  each task's name with the task
    #   {request(task)}                  "PW-31: Fix src/lib/nights.ts: ..."
    for name, task in TASKS.items():
        say(f"[1] {name}:\n      {request(task)}")

    # choose_mode(task, before) picks the mode of each task and says why (the braces are a short for loop).
    #   {name: ... for name, task in ...}  a dict: one entry for each task
    #   choose_mode(task, before)          its value: ("direct", "...")
    modes = {name: choose_mode(task, before) for name, task in TASKS.items()}

    # We print each task's mode and the reason for it.
    #   for name, (mode, why) in ...  fills name; mode, why from the pair
    #   modes.items()                 "bug fix" -> ("direct", "1 file, ...")
    for name, (mode, why) in modes.items():
        say(f"[2] {name}: {mode} ({why})")

    # We start an empty dict for the direct runs, by task name.
    direct = {}

    # We start an empty dict for the planning runs, by task name.
    planned = {}

    # We start an empty dict for the build runs, by task name.
    built = {}

    # We start an empty dict for the files after each run, by task name and way: after["migration", "plan"].
    after = {}

    # We do each scripted task both ways.
    for name, script in SCRIPTS.items():
        # The direct way gets its own copy of the files (dict(before)), so it can't change the other way's.
        after[name, "direct"] = dict(before)

        # The plan way gets its own copy of the files too.
        after[name, "plan"] = dict(before)

        # request() gives the ticket's text, the first message of both ways.
        ticket = request(TASKS[name])

        # run(..., planning=False) does the task directly on its copy, with the ticket as the only message.
        #   script["direct"]         the direct way's replies
        #   after[name, "direct"]    its copy of the files
        #   [{"role": "user", ...}]  the messages: only the ticket
        direct[name] = run(script["direct"], after[name, "direct"], [{"role": "user", "content": ticket}], planning=False)

        # plan_then_build() plans, takes your reply from the script (approval), then builds, on the other copy.
        #   planned[...], built[...] = ...  fills both from the pair
        #   script["approval"]              your reply: "Approved."
        planned[name], built[name] = plan_then_build(ticket, script["plan"], script["build"], script["approval"], after[name, "plan"])

        # We print how many edits the planning made and how many were blocked.
        say(f"[3] {name}, planning: {len(planned[name]['edited'])} edits made, {planned[name]['blocked']} blocked")

        # We print the plan's closing answer and your reply to it.
        say(f"[4] {planned[name]['answer']}\n      you: {script['approval']}")

    # We start an empty dict: for each way, the files that still use moment after the migration.
    left = {}

    # We go through the two ways, direct and plan.
    for mode in ("direct", "plan"):
        # We start an empty list for the files of this way that still use moment.
        still_moment = []

        # We go through the files as this way left them after the migration: path is the file's name, body its text.
        for path, body in after["migration", mode].items():
            # If re.search() finds the whole word moment in the text (\b marks the edge of a word), we add the file's path.
            if re.search(r"\bmoment\b", body):
                still_moment.append(path)

        # We keep this way's list in left, under the way's name: left["direct"] is [API, UI] in this script.
        left[mode] = still_moment

    # For the feature, we take the text of src/lib/waitlist.ts as each way left it (the braces are a short for loop).
    #   {mode: ... for mode in ...}            a dict: one entry per way
    #   after["feature", mode]["src/lib/..."]  that way's waitlist.ts
    waitlist = {mode: after["feature", mode]["src/lib/waitlist.ts"] for mode in ("direct", "plan")}

    # We take the approach from the comment on the first line of each way's file (the braces are a short for loop).
    #   for mode, code in waitlist.items()  each way with its file's text
    #   code.splitlines()[0]                the first line
    #   [3:]                                without the "// " in front
    chosen = {mode: code.splitlines()[0][3:] for mode, code in waitlist.items()}

    #   Good practice: judge plan mode by what it caught (a missed file, a choice you wanted to make) and skip it for tasks where it only adds an approval.

    #   Bad practice: planning every task, or none: a one-line fix pays for an extra approval, and the direct feature run let the model pick the design for you.

    # Step 5:

    # The bug fix: we compare the files after both ways; `same` is True when they match.
    same = after["bug fix", "direct"] == after["bug fix", "plan"]

    # If the files match, the plan only cost one extra approval, and we say so.
    if same:
        bug_fix_result = "same result, one extra approval"
    else:
        # If not, we say the results differ.
        bug_fix_result = "different results"

    # We print whether the bug fix ended the same both ways.
    say(f"[5] bug fix: {bug_fix_result}")

    # The migration: `left` lists, for each way, the files that still use moment after it ran; we print how many.
    say(f"[5] migration, files still using moment in this script:\n      direct {len(left['direct'])}, after a plan {len(left['plan'])}")

    # The feature: `chosen` is the approach on the first line of waitlist.ts, picked by the model going direct and by you after the plan.
    say(f"[5] feature, who decided:\n      direct, Claude: {chosen['direct']}\n      plan, you: {chosen['plan']}")

    # check() prints PASS or FAIL: choose_mode() picked direct for the fix and plan for the other two.
    #   [m for m, _ in modes.values()]  the modes alone, in the tasks' order
    #   == [...]                        True when they are these three
    check("direct chosen for the fix, plan for the others", [m for m, _ in modes.values()] == ["direct", "plan", "plan"])

    # We start an empty list for the edits of each planning run.
    plan_edits = []

    # We go through the planning runs and add each one's list of edited files to plan_edits.
    for planning_run in planned.values():
        plan_edits.append(planning_run["edited"])

    # We check that no planning run edited a file, and the bug fix's planning had its one edit blocked.
    #   not any(plan_edits)                 True when every list is empty
    #   planned["bug fix"]["blocked"] == 1  one edit refused in the bug fix
    check("plan mode made no edit before approval", not any(plan_edits) and planned["bug fix"]["blocked"] == 1)

    # We check that the bug fix came out the same both ways, and the direct run edited only nights.ts (NIGHTS).
    check("bug fix: the plan added nothing", same and direct["bug fix"]["edited"] == [NIGHTS])

    # We check that the direct migration left moment in two files (API and UI), the planned one in none.
    check("migration: the scripted direct run missed 2 files, the planned one none", not left["plan"] and left["direct"] == [API, UI])

    # We check that the planned feature has the 24-hour hold you chose (HOLD_HOURS = 24); the direct one doesn't.
    check("feature: the person's choice is what was built", "HOLD_HOURS = 24" in waitlist["plan"] and "HOLD_HOURS" not in waitlist["direct"])


async def live() -> None:
    """Each task directly, then in plan mode with an approval. Prints what to compare; the judgement is yours."""
    from checks.claude_code import claude_code

    limits = {"strict_mcp_config": True, "max_budget_usd": 1.0, "max_turns": 40}
    note = " Don't install or run anything: this copy has no node_modules."
    for name, task in TASKS.items():
        go = await claude_code(request(task) + note, permission_mode="acceptEdits", **limits)
        plan = await claude_code(request(task) + note, permission_mode="plan", **limits)
        untouched = project_files(plan.project) == project_files()
        print(f"\nlive {name}: the plan (first 600 characters)\n"
              + textwrap.indent((plan.result.result or "[none]")[:600], "      "))
        # Same session, new mode: this is what approving a plan does in the terminal.
        build = await claude_code("Approved. Where you offered options, take the one you recommend." + note, folder=plan.project.parent,
                                  resume=plan.result.session_id, permission_mode="acceptEdits", **limits)
        for label, session in [("direct", go), ("plan + build", build)]:
            cost = session.result.total_cost_usd or 0  # a resumed session's total already includes the planning
            now, old = project_files(session.project), project_files()
            moment = sum("moment" in body for body in now.values())
            print(f"  {label}: {sum(old.get(p) != now[p] for p in now)} files changed, {moment} still mention moment, "
                  f"${cost:.2f}, ended {session.result.subtype}")
        check(f"{name}: no file changed while planning", untouched)


if __name__ == "__main__":
    from claude_env import LIVE

    main()
    if LIVE:
        import asyncio

        asyncio.run(live())
