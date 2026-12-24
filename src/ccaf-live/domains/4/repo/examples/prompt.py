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


def with_examples(system: str, path: Path) -> str:
    """The system prompt for one kind of work. It is the same text in every request of that kind."""
    # Step 4: Apply few-shot prompting: keep the instruction as it is, and put the examples behind it in tags.
    #
    #   If the words changed too, nobody could say whether the examples helped. And an example's numbers must never be mistaken for today's: inside <example> tags they are clearly samples, while today's invoice comes on its own in the message.
    #
    #   Good practice: put few-shot examples in <example> tags after an unchanged instruction, and the real input on its own, so Claude never takes a sample's values for today's.
    #   Bad practice: rewriting the instruction while adding examples: if the results change, nobody can tell whether the words or the examples did it.
    #
    #   So the system prompt is the old instruction, unchanged, with one example file after it: with_examples(system, path) builds it.
    # without_notes(path) takes the <!-- notes for people --> out of the example file, so Claude gets only the examples.
    text = without_notes(path)
    # gaps(text) finds an example without its reason or answer, which would show one answer and nothing to carry over.
    if missing := gaps(text):
        raise SystemExit(f"{path.name} is not complete: {'; '.join(missing)}")
    return f"{system}\n\n{text}"


def borrowed(examples: list[Example], cases: list[str]) -> list[str]:
    """The lines of the examples that are in a test case too. Short lines like "try:" are in every file and don't count."""
    plain = lambda text: {line for raw in text.splitlines() if len(line := " ".join(re.sub(r"^ *\d+ \+ ?", "", raw).split())) >= 12}
    tested = {line for case in cases for line in plain(case)}
    return [line for e in examples for line in sorted(plain(e.given) & tested)]
