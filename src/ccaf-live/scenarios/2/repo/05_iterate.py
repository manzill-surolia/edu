"""
S2.5 · Iterating: an interview, examples and tests before "write the function"
Scenario 2 · Code Generation with Claude Code

WHAT THE EXAM TESTS
  - Input/output examples say more than prose when a description can be read in several ways.
  - Test-driven iteration: write the tests first, then send the failures back until they pass.
  - The interview pattern: let Claude ask questions before it builds something you haven't thought through.
  - Several problems that affect each other go in ONE message; independent problems can go one at a time.

EXAM TRAP
  "It still gets some weights wrong, please fix it." More prose doesn't help. Send the input, the expected
  output and the actual output.

IN CLAUDE CODE you type the same three messages in one session, and Claude runs the test file itself.

RUN
  python 05_iterate.py          scripted replies, no key needed
  python 05_iterate.py --live   real Claude; asks you before it runs the code Claude wrote
"""

from __future__ import annotations

import json
import sys

from claude_env import LIVE, MODEL, get_client, reply, text

IDEA = "I need a Python function parse_weight(text) that turns the weight a seller typed into grams."
DECISIONS = """A comma is a decimal comma: sellers type 1,5 kg. A number without a unit means grams.
Units are g, kg and lb (1 lb = 453.592 g), in any letter case. Round to the nearest whole gram.
Anything you can't read, and any negative weight, returns None. Don't raise an error."""
EXAMPLES = [("1.2 kg", 1200), ("500g", 500), ("750", 750), ("heavy", None)]
MAX_ATTEMPTS = 4
CODE_FORMAT = {"format": {"type": "json_schema", "schema": {
    "type": "object", "properties": {"code": {"type": "string", "description": "Python source, no Markdown"}},
    "required": ["code"], "additionalProperties": False}}}


def ask(client, messages: list, message: str, **options) -> str:
    """Add one user message to the session and return Claude's text."""
    messages.append({"role": "user", "content": message})
    response = client.messages.create(model=MODEL, max_tokens=16000, messages=messages, **options)
    if response.stop_reason != "end_turn":  # refusal, max_tokens, schema_enforcement_failed: no usable answer
        sys.exit(f"Stopped: {response.stop_reason}")
    messages.append({"role": "assistant", "content": response.content})
    return "".join(block.text for block in response.content if block.type == "text")


def run_tests(code: str, tests: list) -> tuple[int, list[str]]:
    """Return how many tests pass, and one line per failure: the input, what came back, what was expected."""
    if LIVE:  # this code came from a model a moment ago: read it before it runs on your machine
        print(f"\n{code}\n")
        if input("Run this code here? [y/N] ").strip().lower() != "y":
            sys.exit("Not run.")
    space: dict = {}
    try:
        exec(code, space)  # noqa: S102 - see the question above
    except Exception as exc:  # noqa: BLE001
        return 0, [f"the code doesn't load: {exc}"]
    failures = []
    for given, expected in tests:
        try:
            got = space["parse_weight"](given)
        except Exception as exc:  # noqa: BLE001
            got = f"{type(exc).__name__}: {exc}"
        if got != expected:
            failures.append(f"parse_weight({given!r}) returned {got!r}, expected {expected!r}")
    return len(tests) - len(failures), failures


def main(client) -> None:
    messages: list = []

    # Step 1: Interview first. One sentence of prose hides decisions nobody has made yet. Claude's questions
    # bring them up now, when an answer costs a line of text and not a rewrite.
    questions = ask(client, messages, f"{IDEA}\nDon't write code yet. Ask me at most 3 short questions about cases "
                                      "I may have forgotten.")
    print("[1] Claude asks:\n" + "\n".join("      " + q for q in questions.splitlines()))

    # Step 2: Answer, and add examples. "Turn it into grams" can be read in several ways; ("heavy", None) can't.
    # The exam's number is two or three. We use four, because each one settles a different case.
    request = f"{DECISIONS}\nExamples:\n" + "\n".join(f"parse_weight({i!r}) == {o!r}" for i, o in EXAMPLES)
    print(f"\n[2] we answer, with {len(EXAMPLES)} examples such as\n      {request.splitlines()[-1]}")

    # Step 3: Write the tests before the code, from the decisions and not from Claude's answer. They go
    # further than the examples, so a function that only copes with the examples fails.
    tests = EXAMPLES + [("1,5 KG", 1500), ("2 lb", 907), ("1.005 kg", 1005), ("-3 kg", None), ("", None)]
    print(f"\n[3] {len(tests)} tests are ready, no code yet")

    message = request + "\nNow write the function."
    for attempt in range(1, MAX_ATTEMPTS + 1):
        # Step 4: Ask for the code in the same session, so Claude still has the questions, the answers and
        # its last attempt. The schema gives us the source only, without any text around it.
        code = json.loads(ask(client, messages, message, output_config=CODE_FORMAT))["code"]
        print(f"\n[4] attempt {attempt}: {len(code.splitlines())} lines of code")

        # Step 5: Let the tests decide whether it is done, not Claude's own opinion and not a quick look.
        passed, failures = run_tests(code, tests)
        print(f"[5]   {passed} of {len(tests)} tests pass")
        if not failures:
            return
        if attempt == MAX_ATTEMPTS:
            break  # nothing more is sent, so don't say it was

        # Step 6: Send every failure with input, result and expected value. All of them sit in one function, where
        # one fix can break another, so they go in one message. Unrelated bugs can go one at a time.
        message = "These tests fail. Fix them together:\n" + "\n".join(failures)
        print("[6]   sent back:\n" + "\n".join("      " + f for f in failures))
    print(f"\nStill failing after {MAX_ATTEMPTS} attempts:\n" + "\n".join("      " + f for f in failures)
          + "\nRead the code yourself, or go back to the examples.")


# Scripted Claude. The first attempt has two real bugs: int() cuts 1004.9999 down to 1004, and the search skips a minus.
FIRST = '''import re

UNITS = {"g": 1, "kg": 1000, "lb": 453.592, "": 1}

def parse_weight(text):
    found = re.search(r"(\\d+(?:[.,]\\d+)?)\\s*(kg|g|lb)?", text.lower())
    if not found:
        return None
    return int(float(found[1].replace(",", ".")) * UNITS[found[2] or ""])
'''
SECOND = FIRST.replace("re.search(r\"(", "re.fullmatch(r\"\\s*(").replace("(kg|g|lb)?\"", "(kg|g|lb)?\\s*\"").replace("int(", "round(")
SCRIPT = [
    reply("end_turn", text("1. Do sellers use a decimal comma, as in 1,5 kg?\n"
                           "2. What does a number without a unit mean?\n"
                           "3. What should I return when I can't read the text?")),
    reply("end_turn", text(json.dumps({"code": FIRST}))),
    reply("end_turn", text(json.dumps({"code": SECOND}))),
]

if __name__ == "__main__":
    main(get_client(SCRIPT))
