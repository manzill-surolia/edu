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

#   Good practice: before you hand Claude a task, ask how many files it touches and whether it has more than one right answer; the two answers decide plan or direct.

#   Bad practice: handing every task over the same way: a one-line fix gets a needless plan, and a multi-file change goes ahead with no plan to catch a missed file.

# Step 1:

TASKS = {
    # PW-31: the `+ 1;` it removes is in one file, and there is one way to fix it.
    "bug fix": {"ticket": "PW-31", "scope": r"\+ 1;", "approaches": ["remove the + 1"]},
    # PW-32: every file that mentions moment changes, but date-fns is the one approach.
    "migration": {"ticket": "PW-32", "scope": r"\bmoment\b", "approaches": ["date-fns"]},
    # PW-33: no file to find yet (scope None), and two approaches that both work: tell everyone, or hold the pitch for the first person.
    "feature": {"ticket": "PW-33", "scope": None,
                "approaches": ["tell everyone, first to book gets it", "hold it for the first person for 24 hours"]},
}


def request(task: dict) -> str:
    return f"{task['ticket']}: {TICKETS[task['ticket']]}"


#   Good practice: use plan mode when a change spans several files or has several valid designs, and go direct for a one-file fix with one right answer.

#   Bad practice: going direct on a multi-file migration: in this scripted run the direct way left moment in 2 files that the plan listed.

def choose_mode(task: dict, files: dict[str, str]) -> tuple[str, str]:
    # Step 2:

    touched = [path for path, body in files.items() if task["scope"] and re.search(task["scope"], body)]
    # More than one valid approach means a decision to make, so plan first, whatever the number of files.
    if len(task["approaches"]) > 1:
        return "plan", f"{len(task['approaches'])} valid approaches"
    # Otherwise the files decide: more than one is planned, a single file goes direct.
    return ("plan", f"{len(touched)} files") if len(touched) > 1 else ("direct", f"{len(touched)} file, 1 approach")


def run(replies: list, files: dict[str, str], messages: list, planning: bool) -> dict:
    """One scripted session on `files`. Returns its closing text and what it did."""
    seen = {"edited": [], "blocked": 0}

    #   Good practice: use Claude Code's plan mode (Shift+Tab) to explore before any change: Claude Code itself refuses edits until you approve, which a prompt can't promise.

    #   Bad practice: only writing 'plan first, don't edit yet' in the prompt: Claude can still try an edit, as in the scripted bug fix, and a prompt alone would let it through.

    def use_tool(name: str, args: dict) -> tuple[str, bool]:
        # Step 3:

        if planning and name in ("Edit", "Write"):
            seen["blocked"] += 1
            return f"Cannot write to {args['file_path']} while in plan mode.", True
        # run_tool(name, args, files) runs every other call, reads and searches included, on the copy of the app in memory.
        output, wrong = run_tool(name, args, files)
        # An edit that went through is recorded, so the checks can see that none happened before the approval.
        if name in ("Edit", "Write") and not wrong:
            seen["edited"].append(args["file_path"])
        return output, wrong

    seen["answer"] = agent_loop(replies, messages, use_tool)
    return seen


#   Good practice: approve or redirect Claude's plan in the same conversation, so the build still has the files it found and the plan in context.

#   Bad practice: starting a fresh session to build with only 'do the migration': Claude has lost what it explored and the plan, and repeats or skips the search.

def plan_then_build(ticket: str, plan: list, build: list, approval: str, files: dict[str, str]) -> tuple[dict, dict]:
    # Step 4:

    messages = [{"role": "user", "content": ticket}]
    # run(plan, files, messages, planning=True) explores and plans, with every edit refused.
    planned = run(plan, files, messages, planning=True)
    # Your reply is added as the next message: the approval, or the option you chose.
    messages.append({"role": "user", "content": approval})
    # run(build, files, messages, planning=False) then builds, with the exploration and the plan still in messages.
    return planned, run(build, files, messages, planning=False)


def main() -> None:
    from demo.plan_replies import API, NIGHTS, SCRIPTS, UI
    from explain import explained

    say = explained({
        1: "Plan mode or direct execution? The tickets tell you enough to choose before Claude makes the first edit.",
        2: "One file and one sensible approach: go direct. Several files or several valid approaches: plan first.",
        3: "Plan mode is enforced by code, not by the prompt: reading works, and edits are refused until you approve.",
        4: "You read the plan while changing your mind is still free. Your reply decides, and only then does Claude build.",
        5: "Compare both ways: a plan is worth it when it finds files you would miss or a choice you want to make yourself.",
    })
    before = project_files()
    for name, task in TASKS.items():
        say(f"[1] {name}:\n      {request(task)}")
    modes = {name: choose_mode(task, before) for name, task in TASKS.items()}
    for name, (mode, why) in modes.items():
        say(f"[2] {name}: {mode} ({why})")

    direct, planned, built, after = {}, {}, {}, {}
    for name, script in SCRIPTS.items():
        after[name, "direct"], after[name, "plan"] = dict(before), dict(before)
        ticket = request(TASKS[name])
        direct[name] = run(script["direct"], after[name, "direct"], [{"role": "user", "content": ticket}], planning=False)
        planned[name], built[name] = plan_then_build(ticket, script["plan"], script["build"], script["approval"], after[name, "plan"])
        say(f"[3] {name}, planning: {len(planned[name]['edited'])} edits made, {planned[name]['blocked']} blocked")
        say(f"[4] {planned[name]['answer']}\n      you: {script['approval']}")

    left = {mode: [p for p, body in after["migration", mode].items() if re.search(r"\bmoment\b", body)] for mode in ("direct", "plan")}
    waitlist = {mode: after["feature", mode]["src/lib/waitlist.ts"] for mode in ("direct", "plan")}
    chosen = {mode: code.splitlines()[0][3:] for mode, code in waitlist.items()}  # the comment on its first line

    #   Good practice: judge plan mode by what it caught (a missed file, a choice you wanted to make) and skip it for tasks where it only adds an approval.

    #   Bad practice: planning every task, or none: a one-line fix pays for an extra approval, and the direct feature run let Claude pick the design for you.

    # Step 5:

    same = after["bug fix", "direct"] == after["bug fix", "plan"]
    say(f"[5] bug fix: {'same result, one extra approval' if same else 'different results'}")
    # The migration: `left` lists, for each way, the files that still use moment after it ran.
    say(f"[5] migration, files still using moment in this script:\n      direct {len(left['direct'])}, after a plan {len(left['plan'])}")
    # The feature: `chosen` is the approach on the first line of waitlist.ts, picked by Claude going direct and by you after the plan.
    say(f"[5] feature, who decided:\n      direct, Claude: {chosen['direct']}\n      plan, you: {chosen['plan']}")

    check("direct chosen for the fix, plan for the others", [m for m, _ in modes.values()] == ["direct", "plan", "plan"])
    check("plan mode made no edit before approval", not any(p["edited"] for p in planned.values()) and planned["bug fix"]["blocked"] == 1)
    check("bug fix: the plan added nothing", same and direct["bug fix"]["edited"] == [NIGHTS])
    check("migration: the scripted direct run missed 2 files, the planned one none", not left["plan"] and left["direct"] == [API, UI])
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
