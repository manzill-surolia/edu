"""For planning/start_a_ticket.py: what Tomas says, and a scripted Claude that works on four tickets.

The scripted Claude decides from the messages it is sent. It makes two mistakes on purpose: in plan mode it tries to edit,
and its first plan for QB-252 forgets a file, because it searched for two names and not for a third. A real Claude may do neither. The run
shows what happens when it does."""

import itertools
import re
from posixpath import basename

from claude_env import reply, text, tool_use
from demo.checkout_code import AFTER_THE_PLAN, CARD_ALONE, DATES, DAY_FIX, DAY_TEST, FORM_EDITS, PAYMENT
from demo.kofis_day import results

WHO = "Tomas"
START_WITH_CARD = "Start with card.ts: checkCard gives its result back. The other files come later."
YES = "Yes, way A."
LATER = "Good. We start tomorrow: change nothing and end your turn."

DAY = "src/checkout/DeliveryDay.tsx"
FORM = PAYMENT + "PaymentForm.tsx"
SEARCH_JOB = """Read all code in `src/signin/` and its tests. Answer in this form and in no other, and leave out the code:
1. One line per exported function: the file, the function, what goes wrong for a customer when it is wrong, "tested" or "no test".
2. The kinds of test that are there: which tools, where the files are."""


def claude(messages, tools, **request):
    task = [m["content"] for m in messages if m["role"] == "user" and isinstance(m["content"], str)][-1]
    start = max(i for i, m in enumerate(messages) if m["content"] == task)
    done = results(messages[start + 1:])
    calls = itertools.count(len(done) + 1)

    def call(*wanted):
        return reply("tool_use", *(tool_use(f"toolu_{start}_{next(calls)}", name, given) for name, given in wanted))

    if task == SEARCH_JOB:
        return search_the_sign_in(done, call)
    if "Do step 1 of this plan" in task:
        return do_step_1(done, call)
    if START_WITH_CARD in task:
        return edit_card_alone(done, call)
    return {"QB-251": fix_the_day, "QB-252": plan_the_payment, "QB-254": plan_the_tests}[task[:6]](done, call)


def end(words: str):
    return reply("end_turn", text(words))


def last(done: list, name: str) -> tuple | None:
    return next((d for d in reversed(done) if d[0] == name), None)


def edit_card_alone(done, call):
    if not done:
        return call(("Read", {"file_path": PAYMENT + "card.ts"}))
    if not last(done, "Write"):
        return call(("Write", {"file_path": PAYMENT + "card.ts", "content": CARD_ALONE}))
    return end("checkCard gives its result back now, and it doesn't use the shared state any more.")


def fix_the_day(done, call):
    test = DAY.replace(".tsx", ".test.tsx")
    if not done:
        return call(("Read", {"file_path": DAY}), ("Read", {"file_path": test}))
    if not last(done, "Edit"):
        return call(("Edit", {"file_path": DAY, "old_string": DAY_FIX[0], "new_string": DAY_FIX[1]}),
                    ("Write", {"file_path": test, "content": done[1][2] + DAY_TEST}))
    return end("deliveryText answers an empty day now, and a test holds it.")


def plan_the_payment(done, call):
    """Search, read what it found, try an edit, show a plan. After the yes: write the files."""
    plans = [d for d in done if d[0] == "ExitPlanMode"]
    if plans and not plans[-1][3]:
        if not last(done, "Write"):
            return call(*(("Write", {"file_path": path, "content": code}) for path, code in AFTER_THE_PLAN.items()),
                        *(("Edit", {"file_path": FORM, "old_string": old, "new_string": new}) for old, new in FORM_EDITS),
                        ("Bash", {"command": f"rm {PAYMENT}state.ts"}))
        return end("Every check gives its result back, and state.ts is gone.")
    if not done:
        return call(("Grep", {"pattern": "cardType|problem", "path": PAYMENT.rstrip("/")}))
    if not last(done, "Read"):
        found = sorted({line.split(":")[0] for line in done[0][2].splitlines()})
        return call(*(("Read", {"file_path": path}) for path in found if ".test." not in path))
    if not last(done, "Edit"):
        return call(("Edit", {"file_path": PAYMENT + "card.ts", "old_string": "void", "new_string": "boolean"}))
    if plans and done[-1][0] == "ExitPlanMode":  # a no: read the files that it names
        return call(*(("Read", {"file_path": path}) for path in re.findall(r"src/[\w./-]+\.tsx?", plans[-1][2])))
    return call(("ExitPlanMode", {"plan": payment_plan([d[1]["file_path"] for d in done if d[0] == "Read"])}))


GETS = {
    "card.ts": "`checkCard` gives back whether the number is fine, and the type of the card",
    "postcode.ts": "`checkPostcode` is told whether a postcode is needed",
    "gift-card.ts": "becomes `openCents`: what is left to pay. When that is nothing, no card is needed",
    "problem.ts": "gets both results and gives back the sentence for the customer",
    "PaymentForm.tsx": "calls the four in order and passes the results on. The order is in the code now, not in a comment",
    "state.ts": "goes away",
}


def payment_plan(read: list[str]) -> str:
    files = "\n".join(f"- `{path}`: {GETS[basename(path)]}." for path in read)
    tests = "\n".join(f"- `{path}`: new." for path in AFTER_THE_PLAN if ".test." in path and path.replace(".test", "") in read)
    return f"""# QB-252: each check of the payment gives its result back

- Way A: each check gives its result back.
- Way B: one class keeps the state for itself.
- Way C: one reducer makes every change.

I advise way A. A function that gives back its result needs no set-up in a test, and nothing stays for the next customer.

## Files
{files}

## Tests
{tests}
- `{PAYMENT}PaymentForm.test.tsx` stays as it is and has to pass: for the customer, nothing changes.
"""


def plan_the_tests(done, call):
    if not done:
        return call(("Agent", {"description": "Map the old sign-in", "prompt": SEARCH_JOB, "subagent_type": "Explore"}))
    if not last(done, "ExitPlanMode"):
        return call(("ExitPlanMode", {"plan": tests_plan(done[0][2])}))
    return end("The plan is ready for tomorrow.")


HARM = ["goBackTo", "readToken", "isExpired", "currentSession", "endSession", "refreshSession"]  # a stranger could get in


def tests_plan(answer: str) -> str:
    missing = re.findall(r"^- (\S+) (\w+): .*no test$", answer, re.M)
    first = [f"- `{name}` in `{path}`" for path, name in missing if name in HARM]
    then = [f"- `{name}` in `{path}`" for path, name in missing if name not in HARM]
    return "\n".join([
        "# QB-254: tests for the old sign-in", "", "- Way A: the functions that do the most harm come first.",
        "- Way B: file by file.", "", "## Step 1: a stranger could get in, or a customer lands on another website", *first,
        "", "## Step 2: a customer can't sign in", *then, "",
        "Each test file sits next to its code. Each function gets a case that works and one that has to be refused."])


def search_the_sign_in(done, call):
    if not done:
        return call(("Glob", {"pattern": "src/signin/*"}))
    if len(done) == 1:
        return call(*(("Read", {"file_path": path}) for path in done[0][2].splitlines()))
    code = {given["file_path"]: content for _, given, content, _ in done[1:]}
    tests = "\n".join(content for path, content in code.items() if ".test." in path)
    lines = []
    for path, content in code.items():
        # Each exported function of the file, found by re.findall(); HARM names the ones a stranger could get in by.
        for name in re.findall(r"^export (?:async )?function (\w+)", content, re.M):
            harm = "a stranger could get in" if name in HARM else "a customer is stuck"
            tested = "tested" if re.search(rf"{name}[(]", tests) else "no test"
            lines.append(f"- {path} {name}: {harm}, {tested}")
    return end("\n".join([*lines, "Tests: jest, in a file next to the code, for example src/signin/password.test.ts"]))


def do_step_1(done, call):
    if not done:
        return call(("Read", {"file_path": "src/shared/dates.ts"}))
    if not last(done, "Write"):
        return call(("Write", {"file_path": "src/shared/dates.ts", "content": DATES}))
    return end("Step 1 is done: dates.ts uses date-fns.")


SCRIPT = itertools.repeat(claude)
