"""For builtin/portal_desk.py and the tests: a question, an issue and a small wish about the claims portal, and a stand-in for Claude.

The stand-in is not Claude. It follows the sentences that the prompt really has, and takes every name, path and piece of text
out of the results that the tools really sent back. So the runs show where each way of looking leads in this code. How often
a real model goes that way is not measured here."""

import re

from backend.issue_tracker import NAMED
from builtin.old_rules import ONE_SEARCH, READ_ALL
from builtin.toolbox import TEST_COMMAND
from claude_env import reply, text, tool_use

QUESTION = "What does pay_claim do, step by step? Which file is each step in?"
# The functions that pay_claim() calls, in order, and the file of each one. A test compares this with the code itself.
FLOW = [("open_claim", "portal/records.py"), ("net_amount", "portal/amounts.py"), ("order_transfer", "portal/transfers.py"),
        ("payout_letter", "portal/letters.py"), ("post_letter", "portal/outbox.py")]

ISSUE = f"Issue #7: {NAMED[7]['title']}. Please fix it. No other message to a customer may change."
# The function that the letter gets its figures from, and the files that use it, under whatever name. A test compares them too.
HELPER = "amount_lines"
USERS = ["portal/emails.py", "portal/letters.py", "portal/statements.py"]

SLIP = "forms/claim_slip.txt"
OLD_LINE, NEW_LINE = "Please keep this slip.", "Office copy: please send it back."
WISH = f'The lowest slip in {SLIP} is for our office. Its last line should be "{NEW_LINE}"'


def scripted_claude(**request):
    """One reply. It gets the same arguments as client.messages.create()."""
    messages, system, done = request["messages"], request["system"], []  # done: (tool, input, what came back, was it an error)
    for asked, came_back in zip(messages[1::2], messages[2::2]):
        uses = [block for block in asked["content"] if block.type == "tool_use"]
        done += [(use.name, use.input, result["content"][0]["text"], result["is_error"]) for use, result in zip(uses, came_back["content"])]
    asked = messages[0]["content"]
    if asked == QUESTION:
        return opens_everything(done) if READ_ALL in system else follows_the_calls(done)
    if asked == ISSUE:
        return searches_once(done) if ONE_SEARCH in system else follows_the_names(done)
    return changes_the_slip(done)


def calls(done: list, *wanted: tuple):
    return reply("tool_use", *(tool_use(f"t{len(done)}-{i}", name, given) for i, (name, given) in enumerate(wanted)))


def end(words: str):
    return reply("end_turn", text(words))


def grep(pattern: str, **more):
    return "Grep", {"pattern": pattern, "output_mode": "content", **more}


def files_read(done: list) -> dict[str, str]:
    """{path: text} of every file that was opened, without the line numbers."""
    opened = {}
    for name, given, came_back, failed in done:
        if name == "Read" and not failed:
            # Each line comes back as "number<tab>text"; line.partition("\t") keeps the text.
            texts = [line.partition("\t")[2] for line in came_back.splitlines()]
            opened[given["file_path"]] = "\n".join(texts)
    return opened


def body_of(function: str, code: str) -> str:
    return re.search(rf"^def {function}\(.*\n((?:    .*\n?|\n)*)", code, re.M)[1]


# ---------------------------------------------------------------------------
# The question: how does a payout go?
# ---------------------------------------------------------------------------
def steps_of(files: dict[str, str]) -> list[str]:
    """What pay_claim() calls, in order."""
    code = next(code for code in files.values() if "def pay_claim" in code)
    return re.findall(r"(\w+)\(", body_of("pay_claim", code))


def tell(files: dict[str, str]):
    where = {function: name for name, code in files.items() for function in re.findall(r"^def (\w+)", code, re.M)}
    return end("\n".join(f"{function} ({where[function]})" for function in steps_of(files)))


def opens_everything(done):
    if not done:
        return calls(done, ("Glob", {"pattern": "**/*"}))
    if len(done) == 1:
        return calls(done, *(("Read", {"file_path": name}) for name in done[0][2].splitlines()))
    return tell(files_read(done))


def follows_the_calls(done):
    if not done:
        return calls(done, grep(r"def pay_claim\b"))
    if len(done) == 1:
        return calls(done, ("Read", {"file_path": done[0][2].split(":")[0]}))
    if len(done) == 2:
        return calls(done, grep(rf"def ({'|'.join(steps_of(files_read(done)))})\b"))
    if len(done) == 3:
        found = {line.split("def ")[1].split("(")[0]: line.split(":")[0] for line in done[2][2].splitlines()}
        return calls(done, *(("Read", {"file_path": found[function]}) for function in steps_of(files_read(done))))
    return tell(files_read(done))


# ---------------------------------------------------------------------------
# The issue: the deductible is in the letter twice.
# ---------------------------------------------------------------------------
def places_to_change(code: str) -> tuple[str, str]:
    """payout_letter() gets the figures from a helper, then adds one line that the helper has already: (helper, that line)."""
    body = body_of("payout_letter", code)
    return re.search(r"lines \+= (\w+)\(", body)[1], next(line for line in body.splitlines(True) if "Deductible" in line)


def searches_once(done):
    if not done:
        return calls(done, grep(r"def payout_letter\b"))
    if len(done) == 1:
        return calls(done, ("Read", {"file_path": done[0][2].split(":")[0]}))
    (name, code), = files_read(done).items()
    helper, _ = places_to_change(code)
    if len(done) == 2:
        return calls(done, grep(helper))
    if len(done) == 3:  # the payout letter is the only call in the list, so the helper seems to be free to change
        line = next(line for line in body_of(helper, code).splitlines() if "Deductible" in line)
        return calls(done, ("Edit", {"file_path": name, "old_string": f",\n{line}", "new_string": "]"}))
    return end(f"I have taken the deductible out of {helper}(). Only the payout letter calls it, so no other message changes.")


def follows_the_names(done):
    if not done:
        return calls(done, grep(r"def payout_letter\b"), ("Glob", {"pattern": "**/*.py"}))
    if len(done) == 2:
        return calls(done, ("Read", {"file_path": done[0][2].split(":")[0]}))
    files = files_read(done)
    letters, code = next(iter(files.items()))
    helper, extra = places_to_change(code)
    folder = next(name.split("/")[0] for name in done[1][2].splitlines() if not name.startswith("tests/"))
    if len(done) == 3:
        return calls(done, grep(helper, path=folder))
    if len(done) == 4:
        wrapper = next(line for line in done[3][2].splitlines() if f"import {helper} as" in line)
        return calls(done, ("Read", {"file_path": wrapper.split(":")[0]}))
    if len(done) == 5:
        wrapper = list(files.values())[1]
        names = re.findall(rf"import {helper} as (\w+)", wrapper) + re.findall(r"^def (\w+)", wrapper, re.M)
        return calls(done, grep("|".join(names), path=folder))
    if done[-1][0] == "Bash":
        return end(f"The payout letter had the deductible from {helper}() and once more itself. I have taken out its own line; "
                   f"{'the tests fail' if done[-1][3] else 'all tests pass'}.")
    if done[-1][0] == "Edit" and not done[-1][3]:
        return calls(done, ("Bash", {"command": TEST_COMMAND}))
    above = "" if done[-1][0] == "Grep" else code[:code.index(extra)].splitlines(True)[-1]  # refused once: one more line
    return calls(done, ("Edit", {"file_path": letters, "old_string": above + extra, "new_string": above}))


# ---------------------------------------------------------------------------
# The wish: one of three slips that look the same.
# ---------------------------------------------------------------------------
def changes_the_slip(done):
    if not done:
        return calls(done, ("Edit", {"file_path": SLIP, "old_string": OLD_LINE, "new_string": NEW_LINE}))
    if len(done) == 1:
        return calls(done, ("Read", {"file_path": SLIP}))
    if len(done) == 2:
        before, _, after = files_read(done)[SLIP].rpartition(OLD_LINE)
        return calls(done, ("Write", {"file_path": SLIP, "content": f"{before}{NEW_LINE}{after}\n"}))
    return end("The slip for the office has the new line. The other two are as they were.")
