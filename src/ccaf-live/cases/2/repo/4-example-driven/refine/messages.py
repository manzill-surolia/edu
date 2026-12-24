"""
The messages to Claude: the sentence, examples, "please fix it", a failure.

The words are the whole difference between the two runs.
  - The model, the system prompt and the first sentence are the same.
"""

from __future__ import annotations

from checks.run_code import NotRun, Result, plain

SYSTEM = """You write Python for a swim club's sign-up program.

Answer with the complete source of one function, transform_user_data(data). data is a dict with the texts dateOfBirth,
email and name, as a person typed them; one can be missing. The function returns a dict. Import nothing except re and
datetime. No example calls, no Markdown."""

SENTENCE = ("Create a function that transforms user input data. Convert dates from 'DD/MM/YYYY' to ISO format, "
            "strip whitespace, and validate email addresses.")


def please_fix(wrong: list[str]) -> str:
    """The kind of message that doesn't help much: it names a topic and shows no case."""
    return f"The {' and '.join(wrong)} are not right yet. Please fix it."


def as_example(number: int, case: dict) -> str:
    return f"Example {number}: {case['shows']}\nInput:  {case['input']!r}\nOutput: {case['output']!r}"


#   Good practice: before asking for code, show the model concrete inputs with their exact outputs, an invalid one included, so a word like 'validate' has one meaning.

#   Bad practice: asking in one sentence, such as 'validate email addresses': the model must guess whether a bad one raises an error, returns False or empties the field.

# We define with_examples(): it returns the first message: the sentence, the examples with their exact results, and a request for the rule.
def with_examples(examples: list[dict]) -> str:
    # Step 2:

    # as_example() writes each example as its number, what it shows, its input and its output (the brackets are a short for loop).
    shown = [as_example(number, case) for number, case in enumerate(examples, 1)]

    # The examples follow the sentence, and the last line asks for the rule, so the function is for every form, not only these; "\n\n".join puts an empty line between the parts.
    return "\n\n".join([SENTENCE, "This is the exact result for each kind of input:", *shown,
                        "The examples show the rule. Write the function for every form, not only for these."])


# We define failing_cases(): it returns what goes back after a version that doesn't pass everything.
def failing_cases(results: list[Result], passed_before: set[int]) -> str:
    # We keep the results that differ from the expected output: the failed cases.
    failed = [r for r in results if r.differs]

    # If the code could not be used at all (NotRun), every case failed for that same reason, so there is one thing to say and not one per case.
    if isinstance(failed[0].actual, NotRun):
        return f"Your code did not run: {failed[0].actual}. Send the complete function again."

    #   Good practice: send each failing case back with its input, expected and actual result, list the cases that pass, and put it all in one message.

    #   Bad practice: vague feedback such as 'the dates are not right': the model has nothing exact to fix, and one issue per message lets each fix undo the last.

    # Step 5:

    # We start an empty list, parts: one text per failed case.
    parts = []

    # We go through every failed Result.
    for r in failed:
        # again marks a case that passed with the last version (its number is in passed_before); other cases get an empty text.
        again = " It passed with your last version." if r.number in passed_before else ""

        # We append one text for the case: its input and expected output, the actual result from plain(r.actual), and r.differs joined with "; " (`!r` prints a value the way Python writes it).
        parts.append(f"Test case {r.number} FAILED: {r.case['shows']}.{again}\nInput:    {r.case['input']!r}\n"
                     f"Expected: {r.case['output']!r}\nActual:   {plain(r.actual)}\nMismatch: {'; '.join(r.differs)}")

    # We list the numbers of the cases that pass now.
    passed = [str(r.number) for r in results if not r.differs]

    # The cases that pass now are listed too, with "Keep them passing."; with none, keep is an empty list.
    keep = [f"Test cases that pass: {', '.join(passed)}. Keep them passing."] if passed else []

    # We return one message: the failed cases, the passing ones and the request to repair the rule, with an empty line between (`*` lays each list out item by item).
    return "\n\n".join([*parts, *keep, "Repair the rule behind it, not only this input. Send the complete function."])
