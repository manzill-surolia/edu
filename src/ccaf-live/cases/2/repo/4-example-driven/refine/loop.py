"""
C2.4 · Examples and the failing case, not "please fix it"
Domain 3 · Claude Code Configuration & Workflows (20%)

WHAT THE EXAM TESTS
  - Two or three examples with input and output are the best way to say
    what you want when a description is read differently each time.
  - Test-driven iteration: write the cases first, run every version
    against them, share the failures until all pass.
  - A failure goes back as input, expected result and actual result,
    with the place where they differ.
  - Requirements that affect each other go in one message. Independent
    ones can go one after the other.

KEY IDEAS
  - An example settles what a sentence leaves open: what a bad value
    turns into, and what an error looks like.
  - Distractor: "say the same requirements again, but stricter". Wrong:
    it is still a description, and Claude still has to guess.
  - Distractor: "dates first, then spaces, then addresses". Wrong here:
    the three meet in one function, so a repair can break another one.
  - Distractor: "let Claude check its own function before it answers".
    Wrong: it doesn't know the result you have in mind.
  - Distractor: "it fails on some dates, please review it". Wrong: the
    failing case says which date, and what should have come out.

RUN
  python -m refine.loop          scripted replies, no key needed
  python -m refine.loop --live   real Claude; shows you each version
                                 and asks before it runs the code
"""

from __future__ import annotations

import json
import sys
import textwrap
from dataclasses import dataclass
from pathlib import Path

from checks.requirements import in_words, look, shown
from checks.run_code import Result, load, run_cases
from claude_env import MODEL
from refine.messages import SENTENCE, SYSTEM, as_example, failing_cases, please_fix, with_examples

MAX_VERSIONS = 4  # after that a person should read the code
CODE_ONLY = {"format": {"type": "json_schema", "schema": {
    "type": "object", "properties": {"code": {"type": "string", "description": "Python source, no Markdown"}},
    "required": ["code"], "additionalProperties": False}}}


@dataclass
class Work:
    """How a run with examples ended."""
    function: object  # the last version, ready to call
    code: str
    versions: int
    failed: list[Result]  # empty: every case passes


def quiet(line: str = "") -> None:
    """The default log: say nothing."""


def ask_for_code(client, messages: list, message: str) -> str:
    """One more message in the same conversation. Returns the source Claude sends."""
    messages.append({"role": "user", "content": message})
    response = client.messages.create(model=MODEL, max_tokens=16000, system=SYSTEM, messages=messages, output_config=CODE_ONLY)
    if response.stop_reason != "end_turn":  # refusal, max_tokens, schema_enforcement_failed: nothing to run
        sys.exit(f"Stopped, there is no version to run: {response.stop_reason}")
    try:
        code = json.loads("".join(b.text for b in response.content if b.type == "text"))["code"].strip()
    except (ValueError, KeyError, TypeError, AttributeError):
        code = ""
    if not code:
        sys.exit("Stopped, there is no version to run: no code in the reply")
    messages.append({"role": "assistant", "content": response.content})
    return code


def without_examples(client, cases: list[dict], say=quiet, approve=None):
    """The problem: the sentence, and then "please fix it". Returns the last version."""
    messages, message = [], SENTENCE
    for version in (1, 2):
        # Step 1: Only the sentence, then only the topic that is wrong. Claude never sees what should come out, so
        # each version is a new guess, and the guess can change in a place that was right before.
        function = load(ask_for_code(client, messages, message), approve)
        met, bad_address = look(function, cases)
        say(f"[1] version {version}: {in_words(met)}")
        say(f"[1]   {cases[1]['input']['email'].strip()} -> {shown(bad_address)}")
        wrong = [what for what, ok in met.items() if not ok]
        if not wrong or version == 2:
            break
        message = please_fix(wrong)
        say(f"[1] we write: {message}")
    return function


def with_cases(client, cases: list[dict], say=quiet, approve=None) -> Work:
    """The fix: examples in the request, every case after every version, and the failing case in the next message."""
    examples = [c for c in cases if c["in_request"]]
    messages, message, passed = [], with_examples(examples), set()
    say(f"[2] {len(cases)} cases are written down. {len(examples)} go into the request, for example:")
    say(textwrap.indent(as_example(2, cases[1]), "      "))
    held_back = [f"case {number}" for number, case in enumerate(cases, 1) if not case["in_request"]]
    say(f"[2] held back: {', '.join(held_back) or 'none'}. Did Claude get the rule, or only the examples?")
    for version in range(1, MAX_VERSIONS + 1):
        # Step 3: Ask for the whole function, in the same conversation, so Claude has the examples and its last
        # version in front of it. The run with "please fix it" is a conversation of its own and doesn't come along.
        code = ask_for_code(client, messages, message)
        function = load(code, approve)
        say(f"[3] version {version}: {len(code.splitlines())} lines of Python")

        results = run_cases(function, cases)
        failed = [r for r in results if r.differs]
        say(f"[4]   {len(results) - len(failed)} of {len(results)} cases pass"
            + "".join(f"; case {r.number} FAILED" + (" (it passed before)" if r.number in passed else "") for r in failed))

        # Step 6: The cases end the loop, not a sentence like "it works now". If a few versions don't get there,
        # more of the same won't help: stop, and let a person read the code and the cases.
        if not failed:
            say(f"[6] every case passes with version {version}: the loop ends")
            break
        if version == MAX_VERSIONS:
            say(f"[6] stopped after {version} versions, not finished: read the code yourself")
            break
        message = failing_cases(results, passed)
        say("[5] sent back:\n" + textwrap.indent(message, "      "))
        passed = {r.number for r in results if not r.differs}
    return Work(function, code, version, failed)


def ask_the_reader(code: str) -> None:
    """--live: a model wrote this code a moment ago. A person reads it before it runs on this computer."""
    print("\n" + textwrap.indent(code, "      ") + "\n")
    if input("Read it. Run this code on your computer? [y/N] ").strip().lower() not in ("y", "yes"):
        sys.exit("Not run.")


def main() -> None:
    from checks.run_code import load_cases
    from claude_env import LIVE, get_client
    from demo import signup_session as demo
    from explain import explained
    from signup.import_forms import import_forms, load_forms

    say = explained({
        1: "Only the sentence goes out. Claude has to guess the results, and every version is a new guess.",
        2: "The results are written down before any code. The same data is the request and the test.",
        3: "Claude writes the whole function. Code looks through it before it runs.",
        4: "Every case runs for every version, also the ones that passed: a repair can break them.",
        5: "The case itself goes back: input, expected, actual, and the place where they differ.",
        6: "The cases end the loop, not Claude's word. After a few versions a person takes over.",
        7: "Real forms hold more than the cases do. A result that can't be right is the next case.",
    })
    cases, forms, approve = load_cases(), load_forms(), ask_the_reader if LIVE else None

    print("BEFORE: the sentence, no examples\n" + textwrap.fill(SENTENCE, 58, initial_indent="  ", subsequent_indent="  "))
    guessed = without_examples(get_client(demo.SENTENCE_ONLY), cases, say, approve)

    print("\nAFTER: a new conversation, the same sentence, with examples")
    work = with_cases(get_client(demo.WITH_EXAMPLES), cases, say, approve)

    say(f"[7] the club's {len(forms)} sign-up forms, through both functions:")
    for label, function in (("BEFORE", guessed), ("AFTER", work.function)):
        done = import_forms(function, forms)
        say(f"[7] {label}: " + ", ".join(f"{len(names)} {what}" for what, names in done.items()))
        for line in done["wrong"]:
            say(f"[7]   wrong {line}")
    for line in done["ask again"]:
        say(f"[7]   ask {line}")
    if LIVE and not work.failed:
        out = Path(__file__).resolve().parents[1] / "out" / "transform_user_data.py"
        out.parent.mkdir(exist_ok=True)
        out.write_text(work.code + "\n", encoding="utf-8")
        print("saved: out/transform_user_data.py")


if __name__ == "__main__":
    main()
