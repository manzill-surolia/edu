"""
C2.3 · Plan mode or direct execution: a migration of 47 files
Domain 3 · Claude Code Configuration & Workflows (20%)

WHAT THE EXAM TESTS
  - Plan mode is for a large change, for several good ways to do it, and
    for decisions about the architecture. Claude looks and proposes; you
    approve before it edits.
  - Direct execution is for a small, clear change: one file, one fix, a
    stack trace that names the line.
  - The usual way is both: plan first, then direct execution that follows
    the approved plan, phase by phase, with a check after each phase.

KEY IDEAS
  - Ask what a wrong start costs. A wrong plan costs a sentence; a wrong
    pattern in 47 files costs the work.
  - What many files share decides the order. A look at one file shows
    next(err), not who answers.
  - Distractor: "try one file, then copy its pattern". Wrong: it works
    alone, and its errors look different from all the others.
  - Distractor: "start at once, plan when it gets difficult". Wrong: the
    request already says that a decision is open.
  - Distractor: "a longer prompt with every step". Wrong: you would have
    to know the answer before anybody has looked at the code.
  - Distractor: "always plan, to be safe". Wrong: for one clear fix the
    plan only repeats the request.

RUN
  python -m session.migrate          scripted replies, no key needed
  python -m session.migrate --live   real Claude plans, then does phase 1
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict

from checks.contract import broken_promises, check_phase, read_routes
from checks.plan_check import check_plan, count, in_short, short
from choose.mode import agreement, choose, size_of, what_to_type
from choose.survey import ERROR_HANDLER, affected, load_shop, needs
from session.loop import Session
from session.prompts import system_prompt
from session.save_copy import save

MAX_PLANS = 5  # after that a person has to talk to Claude, not a program
MAX_FIXES = 2


class Review:
    """The developer at the approval prompt. The three answers are fixed; code finds what is wrong with a plan."""

    def __init__(self, shop: dict[str, str], answers: str, say=print):
        self.shop, self.before, self.answers, self.say, self.plans = shop, dict(shop), answers, say, 0

    def __call__(self, plan: dict) -> tuple[bool, str]:
        self.plans += 1
        findings = check_plan(plan, self.shop)
        self.say(f"[4] plan {self.plans}: {in_short(plan)}")
        self.say("\n".join(f"[4]   - {finding}" for finding in findings) or "[4]   the check finds nothing wrong")

        # Step 5: Answer the plan before a file changes. The developer's answers and the findings go back to Claude as
        # the result of its call, and the session stays in plan mode. Only a plan without findings is approved.
        if findings or self.plans == 1:
            self.say(f"[5] not approved: {count(len(findings), 'finding')} back to Claude" + (", and 3 answers" if self.plans == 1 else ""))
            parts = ["Not approved yet."] + ([self.answers] if self.plans == 1 else [])
            parts += ["A check of the plan found:\n- " + "\n- ".join(findings)] if findings else []
            parts += ["Stop here and end your turn." if self.plans >= MAX_PLANS else "Present a better plan."]
            return False, "\n\n".join(parts)
        changed = [name for name in self.shop if self.shop[name] != self.before.get(name)]
        self.say(f"[5] plan {self.plans} is approved. Files changed so far: {len(changed)}\n[5]   {plan['why']}")
        return True, phase_order(plan, 1, self.shop, self.say)


def phase_order(plan: dict, n: int, shop: dict[str, str], say=print) -> str:
    """The message that starts a phase: its files, the pattern, and what must be the same afterwards."""
    phase, promises = plan["phases"][n - 1], defaultdict(list)
    for route in read_routes(shop).values():
        promises[f"for {route.who}, errors from the {route.errors} handler"].append(route)
    say(f"[6] phase {n} must leave these as they are:")
    for promise, routes in promises.items():
        if mine := [r.name for r in routes if r.file in phase["files"]]:
            say(f"[6]   {', '.join(mine)}: {promise}")
    say(f"[6]   and {sum(r.file not in phase['files'] for routes in promises.values() for r in routes)} routes that move later")
    return (f"Approved. Do phase {n} now and nothing else: {phase['name']}.\nChange only these files: {', '.join(phase['files'])}.\n"
            "Move each route as in the \"after\" of your plan. These must be the same afterwards:\n"
            + "\n".join(f"- {', '.join(r.name for r in routes)}: {promise}" for promise, routes in promises.items())
            + "\nEnd your turn when the files are written.")


def migrate(client, shop: dict[str, str], start: str, answers: str, say=print) -> tuple[Session, list[str] | None]:
    """Plan, review, phase 1, check. Returns the session and the findings after phase 1; None means no plan was approved."""
    before = dict(shop)
    session = Session(client, system_prompt(), shop, "plan", Review(shop, answers, say), say)
    ended = session.send(start)
    if session.plan is None and ended == "done" and session.review.plans == 0:
        ended = session.send("You are still in plan mode. Show your plan with present_plan.")
    if session.plan is None:
        say(f"no plan was approved ({ended}). Files changed: {sum(shop[name] != before.get(name) for name in shop)}")
        return session, None
    phase, moves = session.plan["phases"][0], session.plan["approach"] == "replace"
    findings = check_phase(before, shop, phase, moves)
    for _ in range(MAX_FIXES):
        if not findings or ended != "done":
            break
        ended = session.send("The check after phase 1 found:\n- " + "\n- ".join(findings) + "\nCorrect it, in this phase's files only.")
        findings = check_phase(before, shop, phase, moves)
    return session, findings if ended == "done" else [*findings, f"Claude's turn ended early ({ended})"]


def error_answers(shop: dict[str, str]) -> list[str]:
    """Every place in the shop's code that writes an error answer, with the answer. There should be one."""
    found = {(file, m[0]) for file, text in shop.items() for m in re.finditer(r"\{ success: false.*\}(?=\);)", text) if "test" not in file}
    return [f"{file.split('/')[-1]}: {answer}" for file, answer in sorted(found)]


def direct(client, shop: dict[str, str], request: str) -> tuple[list[str], list[str]]:
    """The problem: the same Claude, but it may edit at once. Returns (files changed, promises broken)."""
    before = dict(shop)
    Session(client, system_prompt(), shop, "acceptEdits").send(request)
    return [n for n in shop if shop[n] != before.get(n)], broken_promises(read_routes(before), read_routes(shop))


def main() -> None:
    from claude_env import LIVE, get_client
    from demo import migration_session as demo
    from explain import explained

    say = explained({
        1: "A title doesn't say how many files it touches. The code does, so measure first.",
        2: "Plan when something is undecided, or many files must change together. If not, edit now.",
        3: "In plan mode Claude looks at the code. The mode decides whether a Write runs, not Claude.",
        4: "The plan is data, so code can check it: every file, the order, and the tests of each phase.",
        5: "Review it while a change costs one sentence. The mode stays plan until a plan is approved.",
        6: "Before the first edit, read from the code what must stay the same.",
        7: "The approved plan changes the mode. Claude edits now, for one phase only.",
        8: "A check decides whether the phase is done, not Claude. Only then does the next one start.",
    })
    print(f"request: {demo.START}\n")
    if not LIVE:  # the problem first: Claude may edit at once and begins with one file
        tried = load_shop()
        changed, broken = direct(get_client(demo.DIRECT), tried, demo.DIRECT_REQUEST)
        print(f'BEFORE: no plan. "{demo.DIRECT_REQUEST}"\n  Claude changed {short(changed)}\n  error answers in the code now:')
        print("\n".join(f"    {line}" for line in error_answers(tried)))
        print("\n".join(f"  - {line}" for line in broken))
        print("  Read alone, users.js looks fine. You see it only next to the\n  other 10 routes, and by then the files are changed.\n")
        print("AFTER: measure, plan, approve, then edit\n")

    shop = load_shop()
    kinds, routes = affected(shop), read_routes(shop).values()
    say(f"[1] {len(kinds)} of {len(shop)} files are tied to Express:")
    say("[1]   " + ", ".join(f"{n} {kind}" for kind, n in Counter(kinds.values()).most_common()))
    say(f"[1] {len(routes)} routes: {sum(ERROR_HANDLER in needs(shop, r.file) for r in routes)} hand their errors to error-handler.js,")
    say(f"[1]   {sum(r.who != 'anyone' for r in routes)} ask authenticate.js who is calling")
    request, others = demo.REQUESTS[0], demo.REQUESTS[1:]
    mode, reasons = choose(request, size_of(request, shop))
    say(f"[2] {request['id']}: {mode}\n[2]   " + "\n[2]   ".join(reasons))
    for other in ("plan", "direct"):
        same = [r for r in others if choose(r, size_of(r, shop))[0] == other]
        say(f"[2] also {other}: " + ", ".join(f"{r['id']} ({count(size_of(r, shop), 'file')})" for r in same))
    both, count_only = agreement(demo.REQUESTS, shop)
    say(f"[2] as the team chose: {both} of {len(demo.REQUESTS)}. By the number of files alone: {count_only}")
    say(f"[2] {what_to_type(request, mode)}")

    before = dict(shop)
    session, findings = migrate(get_client(demo.MIGRATION), shop, demo.START, demo.ANSWERS, say)
    if findings is None:
        return
    changed, now = [name for name in shop if shop[name] != before.get(name)], read_routes(shop).values()
    outside = [name for name in changed if name not in session.plan["phases"][0]["files"]]
    say(f"[7] {count(len(changed), 'file')} changed, {len(outside)} of them outside phase 1")
    say(f"[8] {sum(r.framework == 'fastify' for r in now)} of {len(now)} routes are on Fastify")
    say(f"[8] {sum(r.errors == 'shared' for r in now)} of {len(now)} routes answer errors with the shared handler")
    say("\n".join(f"[8]   - {finding}" for finding in findings) or "[8] the check finds nothing wrong. Now npm test, commit, and:")
    if not findings:
        say('[8] claude --permission-mode acceptEdits "Do phase 2 of @plans/express-to-fastify.md"')
    if LIVE:
        print(f"What Claude wrote is in {save(shop, 'live')}. In that folder: npm install, npm test.")


if __name__ == "__main__":
    main()
