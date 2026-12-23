"""
E2.5 · Plan mode or direct execution: three tasks, both ways
Exercise 2 · Configure Claude Code for a Team Development Workflow

WHAT THE EXAM TESTS
  - Plan mode: Claude explores and proposes, and its file edits are blocked until you approve the plan.
  - Use it for changes across many files, or when there are several valid approaches to choose between.
  - Use direct execution when the change is small and clear, such as a one-file fix.

EXAM TRAP
  Starting directly and "switching to plan mode if it gets complicated", when the task already says it covers
  many files. The complexity is known at the start, so plan at the start. The opposite mistake is planning a
  one-line fix: you approve a plan that is longer than the change.

RUN
  python step5_plan_or_direct.py          scripted replies on a copy of the project in memory, no key needed
  python step5_plan_or_direct.py --live   real Claude Code does each task both ways (9 sessions, up to $1 each)
"""

from __future__ import annotations

import re

from claude_env import LIVE, reply, text, tool_use
from step3_forked_skill import grep, project_files
from team import agent_loop, check, claude_code

# Step 1: The three tasks from the team's tracker. `scope` finds the files a task touches, and `approaches` lists
# the answers that would all be correct. You can fill in both before any code is written.
TASKS = {
    "bug fix": {"ticket": "PW-31: fix src/lib/nights.ts, it counts a night too many.",
                "scope": r"\+ 1;", "approaches": ["remove the + 1"]},
    "migration": {"ticket": "PW-32: replace moment with date-fns in the project.",
                  "scope": r"\bmoment\b", "approaches": ["date-fns"]},
    "feature": {"ticket": "PW-33: tell a waiting list when a pitch becomes free.",
                "scope": None, "approaches": ["tell everyone, first to book gets it", "hold it for the first person for 24 hours"]},
}


def choose_mode(task: dict, files: dict[str, str]) -> tuple[str, str]:
    # Step 2: Two questions decide it. One file and one sensible approach: go direct. If you could describe the
    # change in one sentence, a plan only repeats that sentence.
    touched = [path for path, body in files.items() if task["scope"] and re.search(task["scope"], body)]
    if len(task["approaches"]) > 1:
        return "plan", f"{len(task['approaches'])} valid approaches"
    return ("plan", f"{len(touched)} files") if len(touched) > 1 else ("direct", f"{len(touched)} file, 1 approach")


def run(replies: list, files: dict[str, str], messages: list, planning: bool) -> dict:
    """One scripted session on `files`. Returns its closing text and what it did."""
    seen = {"edited": [], "blocked": 0, "calls": 0}

    def use_tool(name: str, args: dict) -> tuple[str, bool]:
        seen["calls"] += 1
        # Step 3: Plan mode's gate is in the code around Claude, not in the prompt. Reading and searching work;
        # an edit is refused until the plan is approved. (In real Claude Code this covers the file tools. A shell
        # command that runs while planning can still change files, so read what you approve.)
        if planning and name in ("Edit", "Write"):
            seen["blocked"] += 1
            return f"Cannot write to {args['file_path']} while in plan mode.", True
        if name == "Grep":
            return grep(args["pattern"], files), False
        path = args["file_path"]
        if name == "Write":
            files[path] = args["content"]
        elif files.get(path, "").count(args["old_string"]) != 1:
            return "old_string must match exactly once.", True
        else:
            files[path] = files[path].replace(args["old_string"], args["new_string"])
        seen["edited"].append(path)
        return "done", False

    seen["answer"] = agent_loop(replies, messages, use_tool)
    return seen


def plan_then_build(ticket: str, plan: list, build: list, approval: str, files: dict[str, str]) -> tuple[dict, dict]:
    # Step 4: Two phases in one conversation. You read the plan while changing your mind is still free, and your
    # reply carries the decision. The building phase then has the exploration and the approved plan in its context.
    messages = [{"role": "user", "content": ticket}]
    planned = run(plan, files, messages, planning=True)
    messages.append({"role": "user", "content": approval})
    return planned, run(build, files, messages, planning=False)


# ---------------------------------------------------------------------------
# Scripted Claude. The edits are real and are applied to a copy of the project. WHICH files the direct run
# edits is scripted, to show the failure to look for. It says nothing about how often real Claude does that.
# ---------------------------------------------------------------------------
def edits(*changes: tuple[str, str, str]):
    return reply("tool_use", *[tool_use(f"e{i}", "Edit", {"file_path": f, "old_string": old, "new_string": new})
                               for i, (f, old, new) in enumerate(changes)])


def say(words: str):
    return reply("end_turn", text(words))


NIGHTS, API, UI = "src/lib/nights.ts", "src/api/bookings.ts", "src/ui/BookingForm.tsx"
FIX = edits((NIGHTS, "'days') + 1;", "'days');"))
FIRST_FILES = [(NIGHTS, "import moment from 'moment';", "import { differenceInCalendarDays, parseISO } from 'date-fns';"),
               (NIGHTS, "moment(leave).diff(moment(arrive), 'days')", "differenceInCalendarDays(parseISO(leave), parseISO(arrive))"),
               ("package.json", '"moment": "^2.30.1"', '"date-fns": "^4.1.0"')]
OTHER_FILES = [(API, "import moment from 'moment';", "import { isBefore, parseISO, startOfToday } from 'date-fns';"),
               (API, "moment(arrive).isBefore(moment(), 'day')", "isBefore(parseISO(arrive), startOfToday())"),
               (UI, "import moment from 'moment';", "import { format, parseISO } from 'date-fns';"),
               (UI, "moment(arrive).format('ddd D MMM')", "format(parseISO(arrive), 'EEE d MMM')"),
               (UI, "moment(leave).format('ddd D MMM')", "format(parseISO(leave), 'EEE d MMM')")]


def waitlist(rule: str):
    body = f"// {rule}\nexport type Waiting = {{ email: string; pitch: string; since: string }};\n"
    return reply("tool_use", tool_use("w1", "Write", {"file_path": "src/lib/waitlist.ts", "content": body}))


EVERYONE, HOLD = "Tell everyone, first to book gets it.", "Hold it 24 hours for the first person."
SCRIPTS = {
    "bug fix": {"direct": [FIX, say("Removed the extra night.")],
                "plan": [FIX, say("Plan: remove the + 1 in nights.ts.")],
                "build": [FIX, say("Removed the extra night.")], "approval": "Approved."},
    "migration": {"direct": [edits(*FIRST_FILES), say("Replaced moment with date-fns.")],
                  "plan": [reply("tool_use", tool_use("g1", "Grep", {"pattern": "moment"})),
                           say("Plan: 4 files. Format 'ddd D' becomes 'EEE d'.")],
                  "build": [edits(*FIRST_FILES, *OTHER_FILES), say("All 4 files use date-fns.")], "approval": "Approved."},
    "feature": {"direct": [waitlist(EVERYONE), say("Added a waiting list.")],
                "plan": [reply("tool_use", tool_use("g1", "Grep", {"pattern": "createBooking"})),
                         say("Options: tell everyone, or hold it 24 hours. Which?")],
                "build": [waitlist(HOLD), say("Added a waiting list with a 24-hour hold.")], "approval": "Hold it for the first person."},
}


def main() -> None:
    before = project_files()
    for name, task in TASKS.items():
        print(f"[1] {name}:\n      {task['ticket']}")
    modes = {name: choose_mode(task, before) for name, task in TASKS.items()}
    for name, (mode, why) in modes.items():
        print(f"[2] {name}: {mode} ({why})")

    direct, planned, built, after = {}, {}, {}, {}
    for name, script in SCRIPTS.items():
        after[name, "direct"], after[name, "plan"] = dict(before), dict(before)
        ticket = TASKS[name]["ticket"]
        direct[name] = run(script["direct"], after[name, "direct"], [{"role": "user", "content": ticket}], planning=False)
        planned[name], built[name] = plan_then_build(ticket, script["plan"], script["build"], script["approval"], after[name, "plan"])
        print(f"[3] {name}, planning: {len(planned[name]['edited'])} edits made, {planned[name]['blocked']} blocked")
        print(f"[4] {planned[name]['answer']}\n      you: {script['approval']}")

    left = {mode: [p for p, body in after["migration", mode].items() if re.search(r"\bmoment\b", body)] for mode in ("direct", "plan")}
    chosen = {mode: after["feature", mode]["src/lib/waitlist.ts"].splitlines()[0][3:] for mode in ("direct", "plan")}

    # Step 5: What planning bought, task by task, in this scripted run. For the bug fix: nothing, both runs end
    # with the same file. For the migration: the list of files. For the feature: you made the decision, not Claude.
    same = after["bug fix", "direct"] == after["bug fix", "plan"]
    print(f"[5] bug fix: {'same result, one extra approval' if same else 'different results'}")
    print(f"[5] migration, files still using moment in this script:\n      direct {len(left['direct'])}, after a plan {len(left['plan'])}")
    print(f"[5] feature, who decided:\n      direct, Claude: {chosen['direct']}\n      plan, you: {chosen['plan']}")

    check("direct chosen for the fix, plan for the others", [m for m, _ in modes.values()] == ["direct", "plan", "plan"])
    check("plan mode made no edit before approval", not any(p["edited"] for p in planned.values()) and planned["bug fix"]["blocked"] == 1)
    check("bug fix: the plan added nothing", same and direct["bug fix"]["edited"] == [NIGHTS])
    check("migration: the scripted direct run missed 2 files, the planned one none", not left["plan"] and left["direct"] == [API, UI])
    check("feature: the person's choice is what was built", chosen["plan"] == HOLD and chosen["direct"] != HOLD)


async def live() -> None:
    """Each task directly, then in plan mode with an approval. Prints what to compare; the judgement is yours."""
    limits = {"strict_mcp_config": True, "max_budget_usd": 1.0, "max_turns": 40}
    note = " Don't install or run anything: this copy has no node_modules."
    for name, task in TASKS.items():
        go = await claude_code(task["ticket"] + note, permission_mode="acceptEdits", **limits)
        plan = await claude_code(task["ticket"] + note, permission_mode="plan", **limits)
        untouched = project_files(plan.project) == project_files()
        print(f"\nlive {name}: the plan (first 600 characters)\n{(plan.result.result or '[none]')[:600]}")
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
    main()
    if LIVE:
        import asyncio

        asyncio.run(live())
