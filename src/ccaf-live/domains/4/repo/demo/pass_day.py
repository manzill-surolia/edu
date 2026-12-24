"""For review/pass_desk.py: a scripted Claude that reviews PR-68, whole, file by file, and across the files.

It acts out the library page's first and third case studies. It is not a measurement of Claude. What it answers depends on
the request alone:
  - Inside a file it finds what a remark names, if the request holds that file. In a request with more than three files and
    both kinds of rules it looks closely at the first three files, and later only sees what is plain.
  - Between two files it finds something only if the request holds both, and only if that is the one question.
  - What the author's report has settled ("settled") isn't found in a conversation that holds the report.
  - The check judges a claim by the code: it can reject one only if the request holds the file that disproves it.
So if you leave a file out of a request, or send the report along, its finding is gone in the next run."""

import json
import re

from claude_env import reply, text

CLOSE_LOOK = 3  # files that get a close look when everything is asked at once


def remark(at, words, category, level, problem, goes_wrong, settled="", plain=False, other=None):
    return {"file": f"paydesk/{at}.py", "words": words, "category": category, "level": level, "problem": problem, "goes_wrong": goes_wrong,
            "settled": settled, "plain": plain, "other": other and (f"paydesk/{other[0]}.py", other[1])}


NO_ACCOUNT = "leave out an invoice without an account number"
REMARKS = [
    remark("abroad_file", "if not invoice.account", "error_handling", "high", "An invoice without an account is left out without a word",
           "The supplier abroad is never paid, and nobody hears of it", settled=NO_ACCOUNT),
    remark("due_mail", "days < 7", "logic", "medium", "The seventh day is left out", "An invoice that is due in 7 days is not in the mail",
           settled="as fewer than 7 days"),
    remark("money", "int(float(text) * 100)", "logic", "high", "int() cuts off a cent", "19.99 becomes 1998 cents"),
    remark("quick_pay", "bank.transfer(", "error_handling", "medium", "An error of the bank is not caught", "The bank refuses, and the program stops"),
    remark("refund", "pass", "error_handling", "high", "A refund that the bank refuses is shown as paid back",
           "The shop waits for money that never comes", plain=True),
    remark("transfer_file", "if not invoice.account", "error_handling", "high", "An invoice without an account is left out without a word",
           "The supplier is never paid, and nobody hears of it", settled=NO_ACCOUNT),
    # what takes two files to see
    remark("refund", "needs_second(amount)", "contract", "high", "refund asks in dollars, and the limit is in cents",
           "A refund of $9,000 counts as 9,000 cents, so no second person sees it", other=("approval", "return cents > LIMIT")),
    remark("quick_pay", "if invoice.paid", "shared_state", "high", "An invoice in the bank's file is not marked as paid until 6 pm",
           "Somebody presses Pay now at 3 pm, and the invoice is paid twice", other=("transfer_file", "ledger.mark_paid(waiting")),
    remark("money", "int(float(text) * 100)", "contract", "high", "refund gets one cent too few from to_cents",
           "A refund of $19.99 pays back $19.98", other=("refund", "money.to_cents(")),
]
JUDGED = {  # words of a claim -> how sure the check is that it is true, or the file and the line that disprove it
    "An invoice without an account": {"abroad_file": 0.9, "transfer_file": 0.75},
    "The seventh day": 0.95, "int() cuts off": 0.95, "is shown as paid back": 0.9, "in dollars": 0.95, "one cent too few": 0.95, "until 6 pm": 0.8,
    "is not caught": ("paydesk/window.py", "except (LookupError, bank.Refused", "window.py catches it and tells the clerk"),
}


def scripted_claude(**request):
    everything = "\n".join(m["content"] for m in request["messages"])
    code = read_change(request["messages"][-1]["content"])
    fields = request["output_config"]["format"]["schema"]["properties"]["findings"]["items"]["properties"]
    if "verdict" in fields:
        return answer([judge(claim, code) for claim in json.loads(re.search(r"<claims>\n(.*?)\n</claims>", everything, re.S)[1])])

    names, files = fields["category"]["enum"], list(dict.fromkeys(file for file, _, _ in code))
    asks_all = {"logic", "contract"} <= set(names)
    hurried = files[CLOSE_LOOK:] if asks_all else []
    found = []
    for r in REMARKS:
        line = place(code, r["file"], r["words"])
        second = place(code, *r["other"]) if r["other"] else None
        if r["category"] not in names or line is None or (r["other"] and (second is None or asks_all)):
            continue
        if (r["file"] in hurried and not r["plain"]) or (r["settled"] and r["settled"] in everything):
            continue
        finding = {**r, "line": line, "other_file": r["other"] and r["other"][0], "other_line": second}
        found.append({name: finding[name] for name in fields})
    return answer(found)


def judge(claim, code):
    said = next(value for words, value in JUDGED.items() if words in claim["problem"])
    if isinstance(said, tuple):
        file, words, why = said
        seen = place(code, file, words) is not None
        return {"id": claim["id"], "why": why if seen else "Nothing here catches it", "verdict": "rejected" if seen else "confirmed",
                "confidence": 0.95 if seen else 0.5}
    sure = next(value for file, value in said.items() if file in claim["file"]) if isinstance(said, dict) else said
    return {"id": claim["id"], "why": "The code does what the claim says", "verdict": "confirmed", "confidence": sure}


def read_change(message):
    """[(file, line number, code)] as the message shows them."""
    found, file = [], ""
    for line in message.splitlines():
        if re.fullmatch(r"[\w./-]+\.\w+", line):
            file = line
        elif seen := re.match(r" *(\d+) [+ ] ?(.*)", line):
            found.append((file, int(seen[1]), seen[2]))
    return found


def place(code, file, words):
    return next((number for at, number, line in code if at == file and words in line), None)


def answer(findings):
    return reply("end_turn", text(json.dumps({"findings": findings})))


SCRIPT = [scripted_claude] * 13  # one pass, its author, nine files, across the files, the check
