"""
Plan mode or direct execution: a migration of 47 files, Express to Fastify.

First Claude edits one route file at once, and its errors stop matching
the other routes. Then the same request goes the planned way:
  - measure it, and choose plan mode;
  - look in plan mode, review the plan, approve it;
  - do phase 1, with a check behind it.

Run:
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

    # __call__(): reviews one plan, as the developer at the approval prompt does, and says whether it is approved and what goes back.
    #   def __call__(...)    makes the method Python runs when the Review is
    #                        called: self.review(block.input) in
    #                        session/loop.py
    #   self                 the Review: the shop, the answers, plans so far
    #   plan: dict           input: the plan from present_plan, such as
    #                        demo/plan-1.json
    #   -> tuple[bool, str]  returns (approved?, the answer that goes
    #                        back): (False, "Not approved yet. ...")
    def __call__(self, plan: dict) -> tuple[bool, str]:
        # We count this plan.
        self.plans += 1

        # check_plan(plan, self.shop) lists what is wrong with the plan: a forgotten file, a wrong order, a phase without tests.
        findings = check_plan(plan, self.shop)

        # We show the plan in one line, from in_short(plan).
        self.say(f"[4] plan {self.plans}: {in_short(plan)}")

        # We start an empty list for the lines that show the findings.
        finding_lines = []

        # We go through the findings.
        for finding in findings:
            # We add one line for this finding.
            finding_lines.append(f"[4]   - {finding}")

        # We put the lines one under another with "\n".join; with no findings the text is "".
        shown = "\n".join(finding_lines)

        # If there are no findings, we say so instead, so the developer sees that the check ran.
        if not shown:
            shown = "[4]   the check finds nothing wrong"

        # We show the findings, or that there are none.
        self.say(shown)

        #   Good practice: correct the model's plan at the approval step, while no file has changed yet: one sentence now replaces fixing many files later.

        #   Bad practice: approving the first plan as it is (demo/plan-1.json): it forgets package.json and moves the error handler too late, and both surface mid-migration.

        # Step 5:

        # A plan with findings is not approved, and neither is the first plan, which always gets the developer's answers.
        if findings or self.plans == 1:
            # We count the findings.
            finding_count = len(findings)

            # count() writes the number with its word: "5 findings".
            how_many = count(finding_count, "finding")

            # The first plan also gets the developer's 3 answers, so we say so on the same line.
            if self.plans == 1:
                # We note the answers.
                with_answers = ", and 3 answers"
            else:
                # Later plans get no answers, so we add nothing.
                with_answers = ""

            # We show how many findings go back, and the answers for the first plan.
            self.say(f"[5] not approved: {how_many} back to Claude" + with_answers)

            # The reply starts with "Not approved yet.".
            parts = ["Not approved yet."]

            # The first plan also gets the developer's answers (self.answers).
            if self.plans == 1:
                parts.append(self.answers)

            # The findings of check_plan(plan, shop) follow, one per line, if there are any.
            if findings:
                parts.append("A check of the plan found:\n- " + "\n- ".join(findings))

            # After MAX_PLANS plans a person has to talk to the model, so we ask it to stop.
            if self.plans >= MAX_PLANS:
                parts.append("Stop here and end your turn.")
            else:
                # Otherwise we ask for a better plan.
                parts.append("Present a better plan.")

            # We return False (not approved) and the parts joined with empty lines; it goes back to the model as the result of its call.
            return False, "\n\n".join(parts)

        # We start an empty list for the files that differ from the shop as it was before (self.before).
        changed = []

        # We go through every file of the shop.
        for name in self.shop:
            # No file should change while planning; one that differs from before is noted.
            if self.shop[name] != self.before.get(name):
                changed.append(name)

        # We show that the plan is approved, how many files changed so far, and the plan's reason (plan['why']).
        self.say(f"[5] plan {self.plans} is approved. Files changed so far: {len(changed)}\n[5]   {plan['why']}")

        # We return True (approved) and the message that starts phase 1, from phase_order(plan, 1, ...).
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
