"""
Iterate with an interview, examples and tests until the code is right.

Claude asks first; our answers and examples go into the request.
  - Tests are written before the code, from the decisions.
  - Every failure goes back in one message, until all tests pass.

Run:
  python -m workflow.iterate          scripted replies, no key needed
  python -m workflow.iterate --live   real Claude; asks you before it
                                      runs the code Claude wrote
"""

from __future__ import annotations

import json
import sys
import textwrap

from claude_env import LIVE, MODEL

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
        print("\n" + textwrap.indent(code, "      ") + "\n")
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


def agree_on_the_task(client, messages: list, idea: str, decisions: str, examples: list,
                      edge_cases: list, say=print) -> tuple[str, list]:
    """Before any code: returns the request with its examples, and the tests."""
    # Step 1: Start with the interview pattern: having Claude ask questions before it writes any code.
    #
    #   The idea is one sentence, a function that turns the weight a seller typed into grams, and it hides decisions nobody has made yet: is 1,5 kg one and a half kilos? What does a number with no unit mean? Claude's questions bring them up now, while an answer costs a line of text and not a rewrite.
    #
    #   Good practice: ask Claude to ask you a few questions before it writes code, because otherwise it silently picks an answer for every case you didn't mention.
    #   Bad practice: asking for code straight from a one-line idea: Claude guesses what "1,5 kg" or a bare number means, and you find out only when the code is wrong.
    #
    #   So the first message gives the idea and asks for at most 3 short questions and no code: agree_on_the_task(client, messages, idea, decisions, examples, edge_cases, say) starts with it.
    # ask(client, messages, message) adds the idea to the session and returns Claude's questions, with no code yet.
    questions = ask(client, messages, f"{idea}\nDon't write code yet. Ask me at most 3 short questions about cases "
                                      "I may have forgotten.")
    # Each question is printed on a line of its own, so that we can answer every one.
    say("[1] Claude asks:\n" + "\n".join("      " + q for q in questions.splitlines()))

    # Step 2: Answer the questions and add concrete input/output examples, because prose can be read in more than one way.
    #
    #   "Turn it into grams" can be read several ways, but parse_weight('heavy') == None can't: it says what comes back for text that is no weight. Each of the four examples settles a different case: kilos with a point, grams with no space, a bare number, and a word.
    #
    #   Good practice: put a few input and output examples in a request for code, one per kind of case, including an input that should be rejected, so Claude has nothing to guess.
    #   Bad practice: describing the result only in words, such as "turn it into grams": Claude decides by itself what comes back for text that is no weight.
    #
    #   So our answers and the examples, each written as a call and its result, go into one request: agree_on_the_task(client, messages, idea, decisions, examples, edge_cases, say) builds it.
    # The decisions, then one line per example, such as parse_weight('750') == 750, so input and output can't be misread.
    request = f"{decisions}\nExamples:\n" + "\n".join(f"parse_weight({i!r}) == {o!r}" for i, o in examples)
    # The run shows the last example, the one for text that is no weight.
    say(f"\n[2] we answer, with {len(examples)} examples such as\n      {request.splitlines()[-1]}")

    # Step 3: Practise test-driven iteration: writing test suites first, from the decisions, before any code exists.
    #
    #   Tests written after the code tend to check what Claude wrote; written first, they check what was decided. They also go further than the examples, with "1,5 KG", "2 LB", "-3 kg" and an empty text, so a function that only copes with the four examples fails.
    #
    #   Good practice: write the tests from your decisions before Claude writes any code, with edge cases the examples don't show, so the code can't just fit the examples.
    #   Bad practice: asking Claude for tests after the code: they tend to check what the code does, not what you decided, so its mistakes pass.
    #
    #   So the tests are the examples plus the edge cases, ready before the first attempt: agree_on_the_task(client, messages, idea, decisions, examples, edge_cases, say) returns them with the request.
    # Every example is a test too, and each edge case adds a case the examples don't show.
    tests = examples + edge_cases
    # No code exists yet: the tests wait for the first attempt.
    say(f"\n[3] {len(tests)} tests are ready, no code yet")
    return request, tests


def iterate(client, messages: list, request: str, tests: list, say=print) -> bool:
    """Ask, test, send the failures back. True when every test passes."""
    message = request + "\nNow write the function."
    for attempt in range(1, MAX_ATTEMPTS + 1):
        # Step 4: Ask for code generation in the same session, which still holds the questions and the answers.
        #
        #   Claude writes parse_weight in the session where it asked its questions and got our answers and examples, and on a later attempt it also has its own last code and the failures it caused. A new session would have to be told all of that again.
        #
        #   Good practice: ask for the code in the same conversation as the questions and answers, because Claude knows only what is in the messages you send it.
        #   Bad practice: starting a new conversation for the code: Claude knows none of the answers or examples, so you must retell them or it guesses again.
        #
        #   So every attempt is one more message in messages, with a schema that returns the source only: iterate(client, messages, request, tests, say) asks with ask(client, messages, message, output_config=CODE_FORMAT).
        # CODE_FORMAT asks for {"code": ...} alone, so json.loads(...)["code"] is the Python source, with no text around it.
        code = json.loads(ask(client, messages, message, output_config=CODE_FORMAT))["code"]
        # The run prints the size of each attempt, in lines.
        say(f"\n[4] attempt {attempt}: {len(code.splitlines())} lines of code")

        # Step 5: Run every test on every attempt: the tests, not Claude's opinion, measure progressive improvement.
        #
        #   Claude may say the function is done, and the code may look right at a glance, but neither is proof. In the scripted run the first attempt passes 7 of 9 tests, because it reads "1,5 KG" and "2 LB" wrong; only when every test passes is the work done.
        #
        #   Good practice: let tests decide when code is done, and run every test on every attempt, because Claude saying "done", or code that looks right, is not proof.
        #   Bad practice: trusting Claude's "it's done": in this run the first attempt looked fine but failed 2 of 9 tests, on "1,5 KG" and "2 LB".
        #
        #   So each attempt runs against all the tests, and the loop ends when none fails or after MAX_ATTEMPTS (4): run_tests(code, tests) returns how many pass and one line per failure.
        # run_tests(code, tests) loads the code (with --live it asks you first) and calls parse_weight on every test input.
        passed, failures = run_tests(code, tests)
        say(f"[5]   {passed} of {len(tests)} tests pass")
        # No failure: every test passes, so the work is done.
        if not failures:
            return True
        # The last attempt failed too: stop here, before a [6] line could say that the failures were sent back.
        if attempt == MAX_ATTEMPTS:
            break

        # Step 6: Send every failure back, addressing multiple interacting issues in a single detailed message.
        #
        #   In the scripted run the first attempt has two bugs that touch each other: it takes the comma in "1,5 KG" for a thousands separator, and it doesn't know KG in capitals. Fix only the letter case and "1,5 KG" goes from None to 15000, which is worse, so both failures go back together; independent bugs could go one at a time.
        #
        #   Good practice: send all related failures back in one message, each with its input, what came back and what was expected, so Claude can fix them together.
        #   Bad practice: sending one failure at a time: fix only the capital letters and "1,5 KG" goes from None to 15000, a wrong number that is worse than no answer.
        #
        #   So every failing test goes back in one message, with its input, what came back and what was expected, and the loop asks again: iterate(client, messages, request, tests, say) makes that list the next message.
        # One message with all the failures, each line from run_tests(code, tests), such as parse_weight('2 LB') returned None, expected 907.
        message = "These tests fail. Fix them together:\n" + "\n".join(failures)
        # The run shows exactly what was sent back.
        say("[6]   sent back:\n" + "\n".join("      " + f for f in failures))
    print(f"\nStill failing after {MAX_ATTEMPTS} attempts:\n" + "\n".join("      " + f for f in failures)
          + "\nRead the code yourself, or go back to the examples.")
    return False


def main() -> None:
    from claude_env import get_client
    from demo import weight_replies as task
    from explain import explained

    say = explained({
        1: "Task: turn typed weights into grams. Claude asks first, so open decisions come up while an answer costs one line.",
        2: "A description can be read in several ways, an example with its input and result can't.",
        3: "The tests come first and go further than the examples, so code that only copes with the examples fails.",
        4: "We ask in the same session, so Claude still has the questions, the answers and any earlier attempt.",
        5: "The tests decide whether the code is done, not Claude's own opinion and not a quick look.",
        6: "Every failure goes back with its input, result and expected value, all in one message: fixes can affect each other.",
    })
    client, messages = get_client(task.SCRIPT), []
    request, tests = agree_on_the_task(client, messages, task.IDEA, task.DECISIONS, task.EXAMPLES, task.EDGE_CASES, say)
    iterate(client, messages, request, tests, say)


if __name__ == "__main__":
    main()
