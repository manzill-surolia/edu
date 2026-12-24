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

# We define choose_mode(): it picks "plan" or "direct" for a task and says why, as two texts (-> tuple[str, str]).
def choose_mode(task: dict, files: dict[str, str]) -> tuple[str, str]:
    # Step 2:

    # We list the files whose text the task's scope finds with re.search(); a task with no scope (None) touches none yet (the brackets are a short for loop).
    touched = [path for path, body in files.items() if task["scope"] and re.search(task["scope"], body)]

    # If there is more than one valid approach, there is a decision to make, so we plan first, whatever the number of files.
    if len(task["approaches"]) > 1:
        return "plan", f"{len(task['approaches'])} valid approaches"

    # Otherwise the files decide: more than one is planned, one file or none goes direct (an if … else).
    return ("plan", f"{len(touched)} files") if len(touched) > 1 else ("direct", f"{len(touched)} file, 1 approach")


# We define run(): it plays one scripted session on `files`, in plan mode or not (planning), and returns (-> dict) its closing text and what it did.
def run(replies: list, files: dict[str, str], messages: list, planning: bool) -> dict:
    # seen records the files edited and how many edits were blocked.
    seen = {"edited": [], "blocked": 0}

    #   Good practice: use Claude Code's plan mode (Shift+Tab) to explore before any change: Claude Code itself refuses edits until you approve, which a prompt can't promise.

    #   Bad practice: only writing 'plan first, don't edit yet' in the prompt: the model can still try an edit, as in the scripted bug fix, and a prompt alone would let it through.

    # We define use_tool(): it handles each tool call of the session and returns the tool's text and whether it went wrong (-> tuple[str, bool]).
    def use_tool(name: str, args: dict) -> tuple[str, bool]:
        # Step 3:

        # If we are in plan mode (planning) and the call is an Edit or a Write, the code refuses it, whatever the prompt says:
        if planning and name in ("Edit", "Write"):
            # We count the refused call in seen["blocked"].
            seen["blocked"] += 1

            # We return the refusal, with True for went wrong.
            return f"Cannot write to {args['file_path']} while in plan mode.", True

        # run_tool(name, args, files) runs every other call, reads and searches included, on the copy of the app in memory.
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

# We define plan_then_build(): it plans in plan mode, adds your reply, then builds in the same conversation, and returns (-> tuple) both runs' results.
def plan_then_build(ticket: str, plan: list, build: list, approval: str, files: dict[str, str]) -> tuple[dict, dict]:
    # Step 4:

    # The conversation starts with the ticket as the first user message.
    messages = [{"role": "user", "content": ticket}]

    # run(plan, files, messages, planning=True) explores and plans, with every edit refused.
    planned = run(plan, files, messages, planning=True)

    # Your reply is appended as the next message: the approval, or the option you chose.
    messages.append({"role": "user", "content": approval})

    # run(build, files, messages, planning=False) then builds, with the exploration and the plan still in messages; we return both results.
    return planned, run(build, files, messages, planning=False)


# We define main(): it does each ticket directly and with a plan, prints each step with its note, then the PASS or FAIL lines.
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
    for name, task in TASKS.items():
        say(f"[1] {name}:\n      {request(task)}")

    # choose_mode(task, before) picks the mode of each task and says why (the braces are a short for loop).
    modes = {name: choose_mode(task, before) for name, task in TASKS.items()}

    # We print each task's mode and the reason for it.
    for name, (mode, why) in modes.items():
        say(f"[2] {name}: {mode} ({why})")

    # We start four empty dicts: the direct runs, the planning runs, the build runs, and the files after each run.
    direct, planned, built, after = {}, {}, {}, {}

    # We do each scripted task both ways.
    for name, script in SCRIPTS.items():
        # Each way gets its own copy of the files (dict(before)), so one run can't change the other's.
        after[name, "direct"], after[name, "plan"] = dict(before), dict(before)

        # request() gives the ticket's text, the first message of both ways.
        ticket = request(TASKS[name])

        # run(..., planning=False) does the task directly on its copy, with the ticket as the only message.
        direct[name] = run(script["direct"], after[name, "direct"], [{"role": "user", "content": ticket}], planning=False)

        # plan_then_build() plans, takes your reply from the script (approval), then builds, on the other copy.
        planned[name], built[name] = plan_then_build(ticket, script["plan"], script["build"], script["approval"], after[name, "plan"])

        # We print how many edits the planning made and how many were blocked.
        say(f"[3] {name}, planning: {len(planned[name]['edited'])} edits made, {planned[name]['blocked']} blocked")

        # We print the plan's closing answer and your reply to it.
        say(f"[4] {planned[name]['answer']}\n      you: {script['approval']}")

    # For the migration, we list for each way the files that still use moment (re.search() with \b finds the whole word only).
    left = {mode: [p for p, body in after["migration", mode].items() if re.search(r"\bmoment\b", body)] for mode in ("direct", "plan")}

    # For the feature, we take the text of src/lib/waitlist.ts as each way left it.
    waitlist = {mode: after["feature", mode]["src/lib/waitlist.ts"] for mode in ("direct", "plan")}

    # We take the approach from the comment on its first line: splitlines()[0] is that line, and [3:] drops the "// " in front.
    chosen = {mode: code.splitlines()[0][3:] for mode, code in waitlist.items()}

    #   Good practice: judge plan mode by what it caught (a missed file, a choice you wanted to make) and skip it for tasks where it only adds an approval.

    #   Bad practice: planning every task, or none: a one-line fix pays for an extra approval, and the direct feature run let the model pick the design for you.

    # Step 5:

    # The bug fix: we compare the files after both ways; `same` is True when they match.
    same = after["bug fix", "direct"] == after["bug fix", "plan"]

    # We print whether the bug fix ended the same both ways (an if … else inside the f-string).
    say(f"[5] bug fix: {'same result, one extra approval' if same else 'different results'}")

    # The migration: `left` lists, for each way, the files that still use moment after it ran; we print how many.
    say(f"[5] migration, files still using moment in this script:\n      direct {len(left['direct'])}, after a plan {len(left['plan'])}")

    # The feature: `chosen` is the approach on the first line of waitlist.ts, picked by the model going direct and by you after the plan.
    say(f"[5] feature, who decided:\n      direct, Claude: {chosen['direct']}\n      plan, you: {chosen['plan']}")

    # check() prints PASS or FAIL: choose_mode() picked direct for the fix and plan for the other two.
    check("direct chosen for the fix, plan for the others", [m for m, _ in modes.values()] == ["direct", "plan", "plan"])

    # We check that no planning run edited a file, and the bug fix's planning had its one edit blocked.
    check("plan mode made no edit before approval", not any(p["edited"] for p in planned.values()) and planned["bug fix"]["blocked"] == 1)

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
