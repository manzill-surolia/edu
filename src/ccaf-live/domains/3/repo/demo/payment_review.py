"""For ci/pipeline.py: a scripted Claude that reviews ticket QB-271 and writes tests for it.

It decides from the messages it is sent. It leaves out an earlier finding only when the request has it, and a case that a test
covers only when the request says so. In the session in which it wrote the tests, it finds nothing wrong with them. A real
Claude can do better or worse. The script shows what each request holds, not how good a review is."""

import itertools
import re

from claude_env import reply, tool_use
from ci.request import tests_in
from demo.kofis_day import results
from demo.payment_pull_request import HANDLER

# What it can see in the new code: a pattern for two lines, the finding, the fix, the severity.
FINDINGS = [
    (r"async def payment_changed\(message: dict", "Nobody checks who sent the message. Anybody can mark an order as paid.",
     "Check the provider's signature before you read the message.", "critical"),
    (r"set_status\(order_id, status\)", "The status goes into the database unchecked. Any word can end up there.",
     "Accept only the statuses that the provider can send.", "high"),
    (r"except Exception:\n\s+pass", "An error of the database disappears. The provider hears \"received\" and never asks again.",
     "Let the error out, so that the provider sends the message again.", "high"),
    (r"KEY = b\"", "The key is in the code. Whoever can read the repository can sign a message.",
     "Read the key from the environment, and make a new one.", "critical"),
    (r"side_effect = .*\n.*== \{\"received\": True\}", "The test wants the lost payment to stay lost. Whoever repairs the handler "
     "makes this test fail.", "Expect the error, so that the provider sends the message again.", "high"),
]

TESTS = [
    ('''async def test_a_paid_message_is_saved(orders):
    assert await payment_changed(*signed(order_id=17, status="paid"), orders) == {"received": True}
    orders.set_status.assert_awaited_once_with(17, "paid")''', "A paid order that stays open gets a second payment."),
    ('''async def test_an_order_id_is_needed(orders):
    answer = await payment_changed(*signed(status="paid"), orders)
    assert answer.status == 400''', "A message about no order would be lost."),
    ('''async def test_a_false_signature_is_refused(orders):
    answer = await payment_changed(b"{}", "not the signature", orders)
    assert answer.status == 401''', "Anybody could mark an order as paid."),
    ('''async def test_a_failed_payment_makes_the_order_new(orders):
    await payment_changed(*signed(order_id=17, status="failed"), orders)
    orders.set_status.assert_awaited_once_with(17, "new")''', "The customer couldn't pay again."),
    ('''async def test_an_unknown_status_is_refused(orders):
    answer = await payment_changed(*signed(order_id=17, status="refunded"), orders)
    assert (answer.status, answer.kind) == (400, "invalid_request")
    orders.set_status.assert_not_awaited()''', "An order would get a status that the shop doesn't know."),
    ('''async def test_a_broken_database_gets_an_answer(orders):
    orders.set_status.side_effect = ConnectionError("no database")
    assert await payment_changed(*signed(order_id=17, status="paid"), orders) == {"received": True}''',
     "The provider would get no answer."),
]


def claude(messages, tools, **request):
    said = [i for i, m in enumerate(messages) if m["role"] == "user" and isinstance(m["content"], str)]
    task, done = messages[said[-1]]["content"], results(messages[said[-1] + 1:])

    def call(name, *wanted):
        return reply("tool_use", *(tool_use(f"toolu_{len(messages)}_{n}", name, given) for n, given in enumerate(wanted, 1)))

    writes_tests = "tests" in tools[-1]["input_schema"]["properties"]
    if not done:
        paths = [HANDLER] if writes_tests else re.findall(r"^ *\+\+\+ b/(\S+)", task, re.M)
        return call("Read", *({"file_path": path} for path in paths))
    return call("StructuredOutput", tests_for(task) if writes_tests else review(task, wrote_them(messages)))


def wrote_them(messages: list[dict]) -> bool:
    return any("tests" in b.input for m in messages if m["role"] == "assistant" for b in m["content"] if b.type == "tool_use")


def review(task: str, its_own_work: bool) -> dict:
    seen = [] if its_own_work else list(findings_in(task))
    earlier = [(int(number), text) for number, text in re.findall(r'"id": (\d+),.*?"comment": "\w+: (.*?)\\n', task, re.S)]
    known = [text.replace('\\"', '"') for _, text in earlier]
    # A finding from an earlier review is still open when this review finds it again.
    found_now = [f["finding"] for f in seen]
    statuses = []
    for (number, _), text in zip(earlier, known):
        statuses.append({"id": number, "status": "open" if text in found_now else "fixed"})
    return {"earlier": statuses, "findings": [f for f in seen if f["finding"] not in known]}


def findings_in(task: str):
    for part in re.split(r"^ *\+\+\+ b/", task, flags=re.M)[1:]:
        lines = re.findall(r"^ *(\d+) [+ ](.*)$", part, re.M)
        code = "\n".join(text for _, text in lines)
        for pattern, finding, fix, severity in FINDINGS:
            if found := re.search(pattern, code):
                line = int(lines[code.count("\n", 0, found.start())][0])
                yield {"file": part.split("\n")[0], "line": line, "finding": finding, "fix": fix, "severity": severity}


def tests_for(task: str) -> dict:
    tests = [(f"@pytest.mark.asyncio\n{code}\n", why, tests_in(code, {"payment_changed"})[0]) for code, why in TESTS]
    new_tests = []
    for code, why, test in tests:
        # A test is there already when a line of the task ends with what it does, its parts joined by "; ".
        does = "; ".join(test["does"])
        there = any(line.endswith(does) and line.count(";") == len(test["does"]) - 1 for line in task.splitlines())
        if not there:
            new_tests.append({"code": code, "why": why, "name": test["name"]})
    return {"tests": new_tests}


SCRIPT = itertools.repeat(claude)
