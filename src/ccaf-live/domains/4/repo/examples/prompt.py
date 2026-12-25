"""
The prompt with examples: the instruction as it was, then the examples.

  with_examples()  puts one of the three example files behind
                   an instruction, each example in its own tags
  read_examples()  takes a file apart, so the program can check
                   and list the examples
  borrowed()       finds lines an example shares with a test case:
                   Claude would have seen the answer, and the
                   comparison would mean nothing

An example without a reason or an answer stops the run.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from criteria.request import without_notes

HERE = Path(__file__).resolve().parent
INVOICES, REVIEWS, QUESTIONS = HERE / "invoices.md", HERE / "reviews.md", HERE / "questions.md"


@dataclass(frozen=True)
class Example:
    shows: str  # what is hard about it
    layout: str  # invoices only: the layout it stands for
    given: str  # the invoice, the change or the question
    why: str
    answer: str


def read_examples(text: str) -> list[Example]:
    """The examples of a file, in order. A part that is missing is an empty text."""
    found = []
    for head, body in re.findall(r"<example\b([^>]*)>(.*?)</example>", text, re.S):
        named = dict(re.findall(r'(\w+)="([^"]*)"', head))
        part = lambda tags: (re.search(rf"<({tags})>(.*?)</\1>", body, re.S) or ["", "", ""])[2].strip()
        found.append(Example(named.get("shows", ""), named.get("layout", ""), part("invoice|change|question"), part("why"), part("answer")))
    return found


def gaps(text: str) -> list[str]:
    """What is missing. An example without its reason shows one answer, and nothing that fits another case."""
    examples = read_examples(text)
    found = [] if examples else ["there is no example"]
    if len(examples) != len(re.findall(r"<example\b", text)):
        found.append("an <example> is not closed")
    # Each example needs all four parts; getattr(e, part) is empty for a part that is missing.
    for n, e in enumerate(examples, 1):
        for part in ("shows", "given", "why", "answer"):
            if not getattr(e, part):
                found.append(f"example {n} has no {part}")
    return found


#   Good practice: put few-shot examples in <example> tags after an unchanged instruction, and the real input on its own, so the model never takes a sample's values for today's.

#   Bad practice: rewriting the instruction while adding examples: if the results change, nobody can tell whether the words or the examples did it.

# with_examples(): builds the system prompt for one kind of work: the instruction, then the examples.
#   def with_examples(...)  makes a function with this name
#   system: str             input: the instruction, such as INVOICE_TASK
#   path: Path              input: the example file, examples/invoices.md
#   -> str                  returns the system prompt, the same text in
#                           every request of that kind
def with_examples(system: str, path: Path) -> str:
    # Step 4:

    # without_notes(path) reads the example file and takes out the <!-- notes for people -->.
    text = without_notes(path)

    # gaps(text) lists what is missing in the examples: an example without its reason or answer gives ["example 2 has no why"].
    missing = gaps(text)

    # If the list has anything in it, we can't send the examples: one without its reason teaches nothing that fits another case.
    if missing:
        # We put the gaps together into one text with "; ".join(), "; " between them: "example 1 has no why; example 2 has no answer".
        missing_as_text = "; ".join(missing)

        # We stop the run with SystemExit, and its message names the file (path.name, "invoices.md") and what is missing (an f-string).
        raise SystemExit(f"{path.name} is not complete: {missing_as_text}")

    # We return the instruction as it was, an empty line, then the examples (an f-string).
    #   f"..."    a text; each { } is filled with a value
    #   {system}  the instruction, word for word
    #   \n\n      two line breaks: an empty line between
    #   {text}    the examples, without the notes for people
    return f"{system}\n\n{text}"


def borrowed(examples: list[Example], cases: list[str]) -> list[str]:
    """The lines of the examples that are in a test case too. Short lines like "try:" are in every file and don't count."""
    plain = lambda text: {line for raw in text.splitlines() if len(line := " ".join(re.sub(r"^ *\d+ \+ ?", "", raw).split())) >= 12}
    tested = {line for case in cases for line in plain(case)}
    return [line for e in examples for line in sorted(plain(e.given) & tested)]
