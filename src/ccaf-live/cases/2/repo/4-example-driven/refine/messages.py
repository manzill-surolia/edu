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


def with_examples(examples: list[dict]) -> str:
    # Step 2: Show the exact result with examples, before there is any code.
    #   Why: "validate" can mean an error, a flag or an empty field.
    #   - An example with its output means one thing.
    #   - The same data is the test afterwards.
    shown = [as_example(number, case) for number, case in enumerate(examples, 1)]
    return "\n\n".join([SENTENCE, "This is the exact result for each kind of input:", *shown,
                        "The examples show the rule. Write the function for every form, not only for these."])


def failing_cases(results: list[Result], passed_before: set[int]) -> str:
    """What goes back after a version that doesn't pass everything."""
    failed = [r for r in results if r.differs]
    if isinstance(failed[0].actual, NotRun):  # no case ran, so there is one thing to say and not one per case
        return f"Your code did not run: {failed[0].actual}. Send the complete function again."
    # Step 5: Send back each failing case itself, all in one message.
    #   Why: repairs in one function can affect each other.
    #   - The input, the expected result, the actual one, where they differ.
    parts = []
    for r in failed:
        again = " It passed with your last version." if r.number in passed_before else ""
        parts.append(f"Test case {r.number} FAILED: {r.case['shows']}.{again}\nInput:    {r.case['input']!r}\n"
                     f"Expected: {r.case['output']!r}\nActual:   {plain(r.actual)}\nMismatch: {'; '.join(r.differs)}")
    passed = [str(r.number) for r in results if not r.differs]
    keep = [f"Test cases that pass: {', '.join(passed)}. Keep them passing."] if passed else []
    return "\n\n".join([*parts, *keep, "Repair the rule behind it, not only this input. Send the complete function."])
