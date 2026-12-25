"""
Ask Claude with examples, send back the failing case: no "please fix it".

The run asks for the same function twice.
  - First with only a sentence, then "please fix it".
  - Then with examples, every case run after every version,
    and the failing case sent back.

Run:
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


# without_examples(): shows the problem: it asks with the sentence alone, then with "please fix it", and gives back the last version.
#   def without_examples(...)  makes a function with this name; main()
#                              below calls it
#   client                     input: the connection to the model
#   cases: list[dict]          input: the cases of examples/cases.json
#   say=quiet                  where the log goes; quiet writes it nowhere
#   approve=None               with --live, ask_the_reader: a person reads
#                              the code before it runs; None: nobody asks
def without_examples(client, cases: list[dict], say=quiet, approve=None):
    # We start an empty conversation, messages.
    messages = []

    # The first message is the sentence alone (SENTENCE), with no example.
    message = SENTENCE

    # We ask for at most two versions, numbered 1 and 2.
    for version in (1, 2):
        #   Good practice: when the model's code is wrong, send examples of the exact result you expect instead of asking again; the same sentence leaves it guessing.

        #   Bad practice: replying 'please fix it' (demo/versions/sentence_1.py, sentence_2.py): one thing gets fixed and another breaks, because the model still has to guess.

        # Step 1:

        # ask_for_code() sends the message in the same conversation and returns the code the model wrote.
        code = ask_for_code(client, messages, message)

        # load(code, approve) turns the code into a function we can call.
        function = load(code, approve)

        # look() only takes a soft look at dates, spaces and addresses: the model never saw an exact result, so any refusal of a bad address counts.
        #   met          each topic -> is it met? {"dates": True, ...}
        #   bad_address  what came back for the bad address of case 2
        met, bad_address = look(function, cases)

        # We show which of the three topics are ok and which are WRONG, from in_words(met).
        say(f"[1] version {version}: {in_words(met)}")

        # We take the bad address of the second case (cases[1]) without its spaces: "invalid.email@".
        bad_typed = cases[1]["input"]["email"].strip()

        # shown() writes what this version made of that address, on one line.
        bad_result = shown(bad_address)

        # We show the address and what this version made of it.
        say(f"[1]   {bad_typed} -> {bad_result}")

        # We start an empty list, wrong, for the topics that are not met.
        wrong = []

        # We go through each topic with True or False: is it met?
        #   met.items()      pairs of topic and answer: ("spaces", False)
        #   for what, ok in  fills two names from each pair
        for what, ok in met.items():
            # If the topic is not met, we add its name to wrong.
            if not ok:
                wrong.append(what)

        # If nothing is wrong, or this was the second version, we stop asking.
        if not wrong or version == 2:
            break

        # please_fix(wrong) names only the wrong topics and shows no case, so the next version is one more guess.
        message = please_fix(wrong)

        # We show the message we send.
        say(f"[1] we write: {message}")

    # We return the last version of the function.
    return function


# with_cases(): shows the fix: examples in the request, every case run after every version, and the failing case in the next message.
#   def with_cases(...)  makes a function with this name; main() below
#                        calls it
#   client               input: the connection to the model
#   cases: list[dict]    input: the cases of examples/cases.json
#   say=quiet            where the log goes; quiet writes it nowhere
#   approve=None         with --live, ask_the_reader: a person reads the
#                        code before it runs; None: nobody asks
#   -> Work              returns a Work: the last version, its code, how
#                        many versions it took, the cases that still fail
def with_cases(client, cases: list[dict], say=quiet, approve=None) -> Work:
    # We start an empty list, examples, for the cases that go into the request.
    examples = []

    # We go through every case.
    for c in cases:
        # If the case is marked "in_request", it goes into the request as an example; the others are held back to test the rule.
        if c["in_request"]:
            examples.append(c)

    # We start an empty conversation, messages.
    messages = []

    # The first message is the sentence with the examples, from with_examples(examples).
    message = with_examples(examples)

    # No case has passed yet: passed is an empty set.
    passed = set()

    # We show how many cases are written down and how many go into the request.
    say(f"[2] {len(cases)} cases are written down. {len(examples)} go into the request, for example:")

    # as_example() writes the second case (cases[1]) as it reads in the request: "Example 2: a bad address: ...".
    second_example = as_example(2, cases[1])

    # textwrap.indent() puts six spaces in front of each of its lines.
    indented = textwrap.indent(second_example, "      ")

    # We show the indented example.
    say(indented)

    # We start an empty list, held_back, for the cases that are not in the request.
    held_back = []

    # We go through every case with its number, from 1 (enumerate(cases, 1)).
    for number, case in enumerate(cases, 1):
        # If the case is not in the request, we add its name: "case 4".
        if not case["in_request"]:
            held_back.append(f"case {number}")

    # We join the held-back cases into one text: "case 4".
    held_back_text = ", ".join(held_back)

    # If no case is held back, the text is empty, and we write "none" instead.
    if not held_back_text:
        held_back_text = "none"

    # We show the held-back cases.
    say(f"[2] held back: {held_back_text}. Did Claude get the rule, or only the examples?")

    # We ask for at most MAX_VERSIONS versions, numbered from 1.
    for version in range(1, MAX_VERSIONS + 1):
        #   Good practice: let the model write the whole function from the examples, and ask for each later version in the same conversation, so it keeps the examples and its last try.

        #   Bad practice: starting a new chat for each fix: the model no longer has the examples or its last version, so every repair starts from a guess again.

        # Step 3:

        # ask_for_code() sends the message in the same conversation (messages), so the model keeps the examples and its last try, and returns the code.
        code = ask_for_code(client, messages, message)

        # load(code, approve) reads the code for imports it may not use before it runs; with --live, approve lets a person read it first.
        function = load(code, approve)

        # We count the lines of the code: code.splitlines() is a list of them, len() their number.
        line_count = len(code.splitlines())

        # We show how many lines of Python this version has.
        say(f"[3] version {version}: {line_count} lines of Python")

        # run_cases(function, cases) runs every case, also the ones that passed before.
        results = run_cases(function, cases)

        # We start an empty list, failed, for the cases that fail.
        failed = []

        # We go through the Result of every case.
        for r in results:
            # If the result differs from the expected output (r.differs is not empty), the case failed and we add it to failed.
            if r.differs:
                failed.append(r)

        # We count the cases that pass: all of them minus the failed ones.
        pass_count = len(results) - len(failed)

        # We start an empty list, failure_notes: one short text per failed case.
        failure_notes = []

        # We go through every failed case.
        for r in failed:
            # If the case passed with the last version (its number is in passed), the note says so: the repair broke it.
            if r.number in passed:
                before_note = " (it passed before)"
            else:
                # If not, the note adds nothing.
                before_note = ""

            # We add the note for this case: "; case 4 FAILED", and its before_note.
            failure_notes.append(f"; case {r.number} FAILED" + before_note)

        # We show how many cases pass, then the notes, one after the other ("".join puts nothing between them).
        say(f"[4]   {pass_count} of {len(results)} cases pass" + "".join(failure_notes))

        #   Good practice: stop iterating when every test passes, not when the model says 'it works now'; if it still fails after a few versions, read the code yourself.

        #   Bad practice: ending on the model's word, or asking for one more try forever: the code may still fail a case, and the same message again won't change that.

        # Step 6:

        # The cases end the loop, not the model's word: when no case failed, we stop.
        if not failed:
            # We show that every case passes with this version.
            say(f"[6] every case passes with version {version}: the loop ends")

            # break leaves the for loop.
            break

        # After MAX_VERSIONS versions the loop stops unfinished, and Work.failed still holds the cases that fail: a person should read the code now.
        if version == MAX_VERSIONS:
            # We show that the loop stopped and that a person should read the code.
            say(f"[6] stopped after {version} versions, not finished: read the code yourself")

            # break leaves the for loop.
            break

        # failing_cases(results, passed) writes the next message: each failing case with its input, expected and actual result.
        message = failing_cases(results, passed)

        # We show the message that goes back, indented.
        #   "[5] sent back:\n"             the heading, then a new line
        #   textwrap.indent(message, ...)  the message, six spaces in front
        #   +                              puts the two texts together
        say("[5] sent back:\n" + textwrap.indent(message, "      "))

        # We start a new empty set, passed, for the numbers of the cases that pass now, so the next round can mark a case that passed before.
        passed = set()

        # We go through the Result of every case.
        for r in results:
            # If nothing differs, the case passes, and we add its number to passed.
            if not r.differs:
                passed.add(r.number)

    # We return the last version, its code, how many versions it took, and the cases that still fail.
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
