"""For criteria/review_desk.py: a scripted Claude that reviews PR-61 to PR-66, six pull requests of backend/.

It is a list of remarks, written to act out the library page's case studies. It is not a measurement of Claude. Each remark
belongs to one line of code, and the function decides from the request alone what to do with it:
  - unless   a name under "Leave out". When the system prompt has it, the remark is left out.
  - needs    a category. The remark is made only when the schema of the request has it.
  - levels   the level without and with a definition of the levels in the system prompt.
So if you delete a name from criteria/rules.md, its remarks come back. One remark has no name in the rules: it stays.
When the schema asks for a detected_pattern, each remark gives the one in PATTERN_OF (validation/dismissals.py)."""

import json
import re

from claude_env import reply, text

NAMES, WORDING, RISK = "names_and_layout", "comment_wording", "talk_about_a_risk"


def remark(code: str, category: str, problem: str, goes_wrong: str, sure: float, levels=("low", "low"), unless=None, needs=None) -> dict:
    return {"code": code, "category": category, "problem": problem, "goes_wrong": goes_wrong, "sure": sure,
            "levels": levels, "unless": unless, "needs": needs}


REMARKS = [
    # PR-61, the pay run
    remark("dueInvoices = ", "style", "dueInvoices should be due_invoices", "The name breaks the usual style", 0.95, unless=NAMES),
    remark("for n in range(len(dueInvoices) - 1)", "logic", "The loop stops one invoice too early",
           "With 3 due invoices, only 2 are paid", 0.9, ("high", "high")),
    remark("if invoice.amount > 0:", "error_handling", "An amount of 0 or less is skipped without a word",
           "A credit note of -$40.00 is never booked, and nobody hears of it", 0.6, ("low", "high")),
    # PR-62, the supplier search
    remark("import logging", "style", "The imports are not sorted", "The order breaks the usual style", 0.9, unless=NAMES),
    remark("def find_suppliers(name):", "comments", "find_suppliers has no docstring", "A reader has to read the code", 0.85, unless=WORDING),
    remark("database = sqlite3.connect(DATABASE)", "resource", "The database is never closed",
           "Every search leaves a connection open, until no new one can be made", 0.9, ("medium", "medium"), needs="resource"),
    remark("rows = database.execute(f", "security", "The name goes into the SQL text as it is",
           "A name with a quote mark in it changes the query", 0.95, ("high", "high")),
    # PR-63, the payment note
    remark("Sends the note on the day of the payment", "comments", "The docstring says the day of the payment, the code adds 3 days",
           "A payment on Monday brings a note on Thursday", 0.7, ("low", "medium")),
    remark("# get the stuff for the mail", "comments", "The comment is not clear", "\"stuff\" says nothing", 0.75, unless=WORDING),
    remark("if supplier.email:", "error_handling", "A supplier without an address gets no note, and nobody hears of it",
           "The supplier calls and asks where the money is", 0.65, ("high", "medium")),
    # PR-64, the security notes
    remark("Passwords are hashed with bcrypt", "security", "The program stores passwords", "Stored passwords can be stolen", 0.9, ("medium", "medium"), unless=RISK),
    remark("Never write an account number", "security", "Account numbers in a log file", "Whoever reads the log sees them", 0.85, ("high", "high"), unless=RISK),
    remark("keeps account numbers as plain text", "security", "Account numbers lie in exports/ as plain text",
           "Whoever opens the folder can read them", 0.75, ("medium", "high")),
    # PR-65, the usage chart
    remark("def count(event):", "style", "count has no type hints", "The type of event is not clear", 0.95, unless=NAMES),
    remark("if event in COUNTED:", "error_handling", "An event that is not in COUNTED is dropped without a word",
           "Payment notes never show up in the chart", 0.9, ("high", "low")),
    remark("return f\"${cents / 100", "logic", "Money is turned into a float", "A float can't hold every cent exactly", 0.8),
    # PR-66, the list of open invoices
    remark("res = [", "style", "res is not a clear name", "A reader has to guess", 0.85, unless=NAMES),
    remark("key=lambda i: i.due", "style", "i is too short a name", "A reader has to guess", 0.7, unless=NAMES),
]


PATTERN_OF = {  # the construct that each remark is about
    "dueInvoices = ": "naming", "res = [": "naming", "key=lambda i: i.due": "naming", "import logging": "import_order",
    "def find_suppliers(name):": "missing_docstring", "def count(event):": "missing_type_hints",
    "# get the stuff for the mail": "unclear_comment", "Sends the note on the day of the payment": "docstring_mismatch",
    "for n in range(len(dueInvoices) - 1)": "off_by_one", "if invoice.amount > 0:": "silent_skip",
    "if supplier.email:": "silent_skip", "if event in COUNTED:": "silent_skip", "rows = database.execute(f": "sql_in_text",
    "database = sqlite3.connect(DATABASE)": "open_resource", "return f\"${cents / 100": "float_money",
    "Passwords are hashed with bcrypt": "security_note", "Never write an account number": "security_note",
    "keeps account numbers as plain text": "plain_text_secret",
}


def scripted_review(**request):
    system, change = request["system"], request["messages"][-1]["content"]
    fields = request["output_config"]["format"]["schema"]["properties"]["findings"]["items"]["properties"]
    has = lambda name: re.search(rf"^### {name}$", system, re.M) is not None
    findings, file = [], ""
    for line in change.splitlines():
        seen = re.match(r" *(\d+) \+ (.*)", line)
        if not seen:
            file = line if re.fullmatch(r"[\w./-]+\.\w+", line) else file
            continue
        for r in (r for r in REMARKS if r["code"] in seen[2]):
            if (r["unless"] and has(r["unless"])) or (r["needs"] and r["needs"] not in fields["category"]["enum"]):
                continue
            finding = {"file": file, "line": int(seen[1]), "problem": r["problem"], "goes_wrong": r["goes_wrong"],
                       "category": r["category"] if r["category"] in fields["category"]["enum"] else "logic",
                       "level": r["levels"][has("high")], "confidence": r["sure"], "detected_pattern": PATTERN_OF[r["code"]]}
            findings.append({name: finding[name] for name in fields})
    return reply("end_turn", text(json.dumps({"findings": findings})))


SCRIPT = [scripted_review] * 12  # six pull requests, with the old prompt and with the rules (or with a pattern in each finding)
