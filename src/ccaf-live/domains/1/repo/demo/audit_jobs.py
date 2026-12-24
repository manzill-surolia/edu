"""For decomposition/audit_desk.py and decomposition/old_desk.py: a scripted Claude that checks documents and looks for a cause.

It reads the first three documents of a request closely and only skims the rest. That stands for attention that gets thin
when much is in one request. A real model's attention doesn't end at a fixed place, and how much it misses is not measured
here. For the open question it goes by the numbers in the results: it starts with the obvious guess and drops it when a
look-up explains little."""

import json
import re

from claude_env import reply, text, tool_use
from decomposition.file_review import ACROSS, ONE_DOCUMENT
from decomposition.old_desk import ALL_AT_ONCE
from demo.risk_queue import results

CLOSELY = 3  # documents of one request that get full attention
SUBJECT_WORDS = {"ovens": "oven", "floor": "floor", "wiring": "wiring", "walls": "walls", "window": "window"}
AFTER = {"claims": "invoices", "invoices": "paid_twice"}  # what a look-up suggests when it explains little
BECAUSE = {"claims": "there are about as many claims as before, so each one has cost more",
           "invoices": "the invoices are about the same, so more went out than they say"}


def read_documents(message: str) -> list[tuple[str, dict[int, str]]]:
    """The documents of a request: name, and line by number."""
    parts = re.split(r"\n\n(?=[A-Z]+(?:-\d+)?: )", "\n\n" + message)[1:]
    return [(part.partition(":")[0], {int(n): line for n, line in re.findall(r"^(\d+)\. (.*)$", part, re.M)}) for part in parts]


def points_inside(lines: dict[int, str]) -> list[dict]:
    return [{"what": "labour without the number of hours", "line": n} for n, line in lines.items() if line.startswith("Labour:")]


def facts_in(lines: dict[int, str]) -> list[dict]:
    facts = [{"about": "dates", "says": line, "line": n} for n, line in lines.items() if re.search(r"\d{4}-\d\d-\d\d", line)]
    # Then each line once for every subject whose word from SUBJECT_WORDS it holds.
    for n, line in lines.items():
        for subject, word in SUBJECT_WORDS.items():
            if word in line.lower():
                facts.append({"about": subject, "says": line, "line": n})
    return facts


def points_between(facts: list[dict]) -> list[dict]:
    """Work before the damage, and another number of the same things. Each fact names its document."""
    points = []
    for came in (f for f in facts if "water came in" in f["says"]):
        day = re.search(r"\d{4}-\d\d-\d\d", came["says"])[0]
        for work in (f for f in facts if f["says"].startswith("Work done")):
            if (done := re.search(r"\d{4}-\d\d-\d\d", work["says"])[0]) < day:
                points.append({"document": work["document"], "against": came["document"], "line": work["line"],
                               "what": f"the work was done on {done}, before the water came in on {day}"})
    count = {f["document"]: (int(m[1]), f["line"]) for f in facts if (m := re.match(r"(\d+) ovens", f["says"]))}
    for name, (billed, line) in count.items():
        if name.startswith("INV") and "REPORT" in count and billed != count["REPORT"][0]:
            points.append({"document": name, "against": "REPORT", "line": line,
                           "what": f"{billed} ovens on the invoice, {count['REPORT'][0]} beyond repair in the report"})
    return points


def checker(system: str, message: str) -> dict:
    if system == ACROSS:
        return {"points": points_between([fact for facts in json.loads(message).values() for fact in facts])}
    documents = read_documents(message)
    if system == ONE_DOCUMENT:
        return {"points": points_inside(documents[0][1]), "facts": facts_in(documents[0][1])}
    close = documents[:CLOSELY]  # the rest is only skimmed, so nothing is noticed there
    inside = [{"document": name, "against": None, **point} for name, lines in close for point in points_inside(lines)]
    return {"points": inside + points_between([{"document": name, **fact} for name, lines in close for fact in facts_in(lines)])}


def investigator(messages: list[dict], call):
    done = [(tool, result) for tool, result, failed in results(messages) if not failed]
    if not done:  # the map names the kinds of damage, the largest rise first
        first = re.search(r"has changed: (\w+)", messages[0]["content"])[1]
        return call("write_plan", steps=[{"kind": first, "what": "claims"}, {"kind": "storm", "what": "claims"}],
                    because=f"most of the rise is in {first} damage, and there was a storm")
    tool, last = done[-1]
    if tool == "report_cause":
        return reply("end_turn", text("The cause is filed, with the look-ups as evidence."))
    if tool == "write_plan":
        return call("compare_months", **last["to_do"][0]) if last["to_do"] else reply("end_turn", text("I have found no cause."))
    if int(last["explained_so_far"][:-1]) >= int(last["enough"][:-1]):
        return call("report_cause", cause=f"{last['november']} {last['kind']} claims were paid twice. {last.get('who', '')}".strip())
    plan = [result for name, result in done if name == "write_plan"][-1]["to_do"]
    rest = [step for step in plan if (step["kind"], step["what"]) != (last["kind"], last["what"])]
    if last["what"] not in AFTER:
        return call("write_plan", steps=rest, because=f"no {last['kind']} claims were paid twice")
    return call("write_plan", steps=[{"kind": last["kind"], "what": AFTER[last["what"]]}, *rest], because=BECAUSE[last["what"]])


def scripted_claude(**request):
    messages = request["messages"]
    if request["system"] in (ONE_DOCUMENT, ACROSS, ALL_AT_ONCE):
        return reply("end_turn", text(json.dumps(checker(request["system"], messages[0]["content"]))))

    def call(name: str, **args):
        return reply("tool_use", tool_use(f"t{len(messages)}", name, args))

    return investigator(messages, call)


SCRIPT = [scripted_claude] * 60  # one per call to Claude; more than the program needs
