"""
Why was SO-15 accepted? The case, the questions on the way to its cause, and a scripted Claude for every role.

It looks at the code only through the tools, and it uses closely_read() of long_day.py: it skims the middle of a long request.
So what it can say at the end depends on where the code has put the findings. It makes one slip on purpose: its first finding is a
guess with a made-up quote. crash_claude() is the same Claude on a day on which the connection breaks off.
"""

from __future__ import annotations

import itertools

from agent.loop import as_text
from backend import case_files
from claude_env import reply, text, tool_use
from demo.long_day import CLOSE, closely_read

ENTRY = next(e for e in case_files.case_file("rent paid twice") if "SO-15 created" in e["text"])
WHY = (f"Complaint K-118. Log entry {ENTRY['entry']} of {ENTRY['day']}: \"{ENTRY['text']}\" SO-14 was made in a branch on 2026-03-04. "
       "Why did CORE2 accept SO-15?")
NEXT_DAY = "Would CORE2 accept a second order like SO-14 today? SO-14 was made in a branch on 2026-03-04."

WAY_IN = "Which checks does an order from the phone desk go through?"
CHECK = "What does find_double() compare, and how is it made?"
OLD_KEYS = "Which match_key did older orders get? See migrations."
TODAY = "What does find_double() in orders/double.py compare now?"
QUESTIONS = [WAY_IN, CHECK, OLD_KEYS]

# What each question makes Claude look at, in this order. (words, folder) is a search, a text is a file.
ROUTES = {
    WAY_IN: ["desks/phone.py", "orders/intake.py", "orders/checks.py"],
    CHECK: [("match_key", "orders"), "orders/double.py", "orders/match_key.py"],
    OLD_KEYS: [("match_key", "migrations"), "migrations/m0031_match_key.py", "migrations/m0033_app_keys.py", "migrations/m0034_keys_are_unique.py",
               "migrations/runner.py"],
    TODAY: ["orders/double.py"],
}
ANSWERS = {
    WAY_IN: "It goes through intake.accept(), like every order. Three checks look at it, and find_double() is one of them.",
    CHECK: "Only the match_key. A new order gets one from its account, payee account, amount and day.",
    OLD_KEYS: "0031 gave them a key made of their own number. 0033 made the real one, but only for orders from the app.",
    TODAY: "It compares the four fields themselves. It no longer looks at the match_key.",
}
# A line of the code -> what Claude writes down when it reads it: where, finding
SEES = {
    "return intake.accept(order, desk=\"phone\", made_on=made_on)": ("take_order", "hands the order to intake.accept(), as every desk does"),
    "\"phone\": (wrong_day, over_limit, find_double),": ("CHECKS", "the phone desk has three checks, find_double is one of them"),
    "if other[\"match_key\"] == order[\"match_key\"]:": ("find_double", "compares the match_key and nothing else"),
    "KEY_FIELDS = (\"account\", \"payee_account\", \"amount\", \"day\")": ("make_key", "makes a new order's key from account, payee account, amount and day"),
    "order[\"match_key\"] = f\"OLD-{number}\"": ("up", "gave each order of before 2026-03-12 a key made of its own number"),
    "if order[\"made_at\"] == \"app\":": ("up", "made the real key later, but only for orders from the app"),
    "if all(other[field] == order[field] for field in fields):": ("find_double", "compares the four fields and no longer the match_key"),
}
MARKS = [line for line, (where, _) in SEES.items() if where in ("find_double", "up")][:3]  # the three that explain why SO-15 was accepted
GUESS = {"file": "desks/phone.py", "where": "take_order", "quote": "# no check for doubles on the phone",
         "finding": "a phone order is usually not checked for doubles"}

CAUSE = ("CORE2 did check SO-15, but orders/double.py compares only the match_key. SO-14 had no real one: "
         "migrations/m0031_match_key.py made it from the order's number, and migrations/m0033_app_keys.py repaired only the orders from "
         "the app. SO-14 is from a branch.")
TYPICAL = "In systems like this, a double order usually comes from two requests at the same moment. A lock around the check would help."
NO_LONGER = ("No. orders/double.py was changed and now compares the four fields, so the old keys from migrations/m0031_match_key.py no "
             "longer matter.")


def says(words: str) -> object:
    return reply("end_turn", text(words))


def look(step, call_id: str) -> object:
    if isinstance(step, str):
        return tool_use(call_id, "read_file", {"file": step})
    return tool_use(call_id, "search_code", {"words": step[0], "folder": step[1]})


def newest_question(messages: list[dict]) -> tuple[int, str]:
    return max((i, m["content"]) for i, m in enumerate(messages) if isinstance(m["content"], str))


def calls_since(messages: list[dict], start: int) -> list:
    return [b for m in messages[start:] if m["role"] == "assistant" for b in m["content"] if b.type == "tool_use"]


def newest_texts(messages: list[dict]) -> list[str]:
    blocks = messages[-1]["content"]
    return [] if isinstance(blocks, str) else [b["content"][0]["text"] for b in blocks]


def explorer(messages: list[dict]) -> object:
    """Writes down what the file it has just read shows, then opens the next one."""
    notes, _, question = messages[0]["content"].rpartition("YOUR QUESTION\n")
    done, call_id = calls_since(messages, 1), f"t{len(messages)}"
    if done and done[-1].name == "read_file":
        file = done[-1].input["file"]
        # Each line of SEES that is in a text newest_texts(messages) returns becomes a finding, with where it is.
        found = []
        for line, (where, finding) in SEES.items():
            for body in newest_texts(messages):
                if line in body:
                    found.append({"file": file, "where": where, "quote": line, "finding": finding})
        if file == GUESS["file"]:  # the slip: a guess first
            return reply("tool_use", tool_use(call_id, "save_finding", GUESS))
        if found:
            return reply("tool_use", *(tool_use(f"{call_id}-{n}", "save_finding", args) for n, args in enumerate(found)))
    if done and done[-1].input == GUESS:
        line = next(line for line, (where, _) in SEES.items() if where == GUESS["where"])
        return reply("tool_use", tool_use(call_id, "save_finding", {**GUESS, "quote": line, "finding": SEES[line][1]}))
    looked = [call for call in done if call.name != "save_finding"]
    route = [step for step in ROUTES[question] if f"- {step}, " not in notes]  # what is noted isn't read again
    return says(ANSWERS[question]) if len(looked) == len(route) else reply("tool_use", look(route[len(looked)], call_id))


def coordinator(messages: list[dict]) -> object:
    """Asks what the notes don't answer yet, one question after the other. Then it explains the case, if it can."""
    seen = closely_read(as_text(messages))
    case, asked = messages[0]["content"], {call.input["question"] for call in calls_since(messages, 0)}
    next_day = case.endswith(NEXT_DAY)
    for question in [TODAY] if next_day else QUESTIONS:
        if question not in asked and f". {question}\n   " not in case:
            return reply("tool_use", tool_use(f"t{len(messages)}", "explore", {"question": question}))
    if next_day:
        return says(NO_LONGER if "no longer the match_key" in seen else TYPICAL)
    return says(CAUSE if all(finding in seen for line, (_, finding) in SEES.items() if line in MARKS) else TYPICAL)


def old_session(messages: list[dict]) -> object:
    start, question = newest_question(messages)
    if question == NEXT_DAY:
        return says("Yes, nothing in the code would stop it.")
    if question == WHY:
        seen = closely_read(as_text(messages))
        return says(CAUSE if all(line in seen for line in MARKS) else TYPICAL)
    done, route = calls_since(messages, start), ROUTES[question]
    return says(ANSWERS[question]) if len(done) == len(route) else reply("tool_use", look(route[len(done)], f"t{len(messages)}"))


def claude(**request) -> object:
    """Plays every role. The system prompt says which one."""
    from exploration import explorer as explorers  # here, because they are the programs that use this file
    from exploration.find_cause import COORDINATOR

    roles = {COORDINATOR: coordinator, explorers.EXPLORER: explorer}
    return roles.get(request["system"], old_session)(request["messages"])


def crash_claude(**request) -> object:
    """The connection breaks off when the file about the app's keys is on its way to Claude."""
    if "RAN_ON = \"2026-03-16\"" in "".join(newest_texts(request["messages"])):
        raise ConnectionError("The connection is lost")
    return claude(**request)


SCRIPT = itertools.repeat(claude)
CRASH = itertools.repeat(crash_claude)
