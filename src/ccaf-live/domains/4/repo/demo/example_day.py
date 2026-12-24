"""For examples/example_desk.py: a scripted Claude that reads five documents, reviews PR-67 and picks a tool for a question.

It acts out the library page's three case studies. It is not a measurement of Claude. What it answers depends on the request
alone: `needs` is what an example says that it is about. When the system prompt has an example with those words, it gives
the second answer, otherwise the first. So if you delete an example from examples/, its mistakes come back in the next run.
Quick Courier's slip has no example of its own. Its date needs the reason in the mail's example; the deposit stays unread."""

import json
import re

from claude_env import reply, text, tool_use

SCAN, MAIL, DOTS = "letters where digits belong", "four dates in one text", "is it 05.02. or 02.05.?"
NOBODY_HEARS, CALLER_TELLS, HIDDEN = "nobody is left to hear of the error", "the caller tells a person", "a try that turns the error into an answer"
ONE_SOURCE, A_PROMISE = "it sounds like a check, but one source knows", "a promise, not a booking"

INVOICES = [  # words of the document, supplier, number, the date without and with the example it needs, total
    ("Invoice no.:    HP-4417", "Harbor Paper", "HP-4417", "2026-03-13", "2026-03-13", None, 1250.0),
    ("HP-44l7", "Harbor Paper", "HP-4417", None, "2026-03-13", SCAN, 1250.0),
    ("Did you get our bill?", "Harbor Paper", "HP-4417", "2026-03-11", "2026-03-13", MAIL, 1250.0),
    ("Noordzee Linnen", "Noordzee Linnen", "0912", "2026-04-03", "2026-03-04", DOTS, 930.0),
    ("Quick Courier", "Quick Courier", "77", "2026-03-10", "2026-03-17", MAIL, 60.0),
]
REMARKS = [  # code, the remark, what goes wrong, level, the example that keeps it away, the example it needs
    ("return bank.fetch(account)", "balance has no try", "The bank is offline and the error goes up", "medium", CALLER_TELLS, None),
    ("return sum(balance(", "total has no try", "One account can't be read and the error goes up", "medium", CALLER_TELLS, None),
    ("if balance(account) < limit:", "evening_check has no try, and only the clock calls it",
     "The bank is offline at 6 pm: no check, and nobody is told", "medium", None, None),
    ("return True", "No answer from the bank counts as enough money", "The bank is offline, and payments leave without cover",
     "high", None, HIDDEN),
]
CHOICES = [  # words of the question, the tool without and with the example it needs
    ("Is HP-4417 paid", "compare_sources", "read_ledger", ONE_SOURCE),
    ("What did we pay", "read_ledger", "read_ledger", None),
    ("agree to wait", "read_ledger", "search_mail", A_PROMISE),
    ("Who is right", "compare_sources", "compare_sources", None),
]


def scripted_claude(**request):
    system, message = request["system"], request["messages"][-1]["content"]
    taught = lambda example: example is None or f'shows="{example}"' in system

    if "tools" in request:
        _, plain, better, needs = next(c for c in CHOICES if c[0] in message)
        name = better if taught(needs) else plain
        return reply("tool_use", tool_use("t1", name, {"words": "0912"} if name == "search_mail" else {"invoice_number": "HP-4417"}))

    if "findings" in request["output_config"]["format"]["schema"]["properties"]:
        findings = []
        for number, code in re.findall(r"^ *(\d+) \+ (.*)$", message, re.M):
            for words, problem, goes_wrong, level, unless, needs in REMARKS:
                if words in code and taught(needs) and not (unless and taught(unless)):
                    findings.append({"file": "paydesk/balance.py", "line": int(number), "category": "error_handling",
                                     "problem": problem, "goes_wrong": goes_wrong, "level": level})
        return reply("end_turn", text(json.dumps({"findings": findings})))

    _, supplier, number, plain, better, needs, total = next(i for i in INVOICES if i[0] in message)
    record = {"supplier": supplier, "invoice_number": number, "invoice_date": better if taught(needs) else plain, "total": total}
    return reply("end_turn", text(json.dumps(record)))


SCRIPT = [scripted_claude] * 20  # five documents, one pull request and four questions, without and with the examples
