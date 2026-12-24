"""
A new prompt, tried on a few documents before it goes in a batch.

A mistake in a prompt costs a whole batch, and up to a day.
  - The sample goes as ordinary calls: its answers come in minutes.
  - The check of validation/ says which first answers pass.
  - Only a prompt that passes on the whole sample builds the batch.
"""

from __future__ import annotations

from functools import partial

from backend.invoices import text_of
from batches.failures import Answer, read_result
from batches.pages import document_request
from batches.send import send_now
from extraction.request import SYSTEM
from validation.checks import check

SAMPLE = ["HP-4417-pdf", "NL-0912", "BF-61"]  # a label layout, a date with dots, amounts in a sentence
DAY_FIRST = "A date with dots (04.03.2026) puts the day first."
TOMORROW = f"{SYSTEM}\n{DAY_FIRST}"  # today's prompt with one rule more


#   Good practice: try a new prompt on a few hard documents as normal calls before sending a big batch, and send the batch only when they all pass.

#   Bad practice: trusting a changed prompt because it reads well and batching every document with it: a new mistake repeats in every answer you paid for.

# We define try_on_sample(): it sends a new prompt to a few documents as ordinary calls and returns each first answer (-> dict of Answer).
def try_on_sample(client, system: str, sample: list[str] = SAMPLE) -> dict[str, Answer]:
    # Step 8:

    # send_now() sends each document's request, with the new prompt put in as "system" (`a | b` merges two dicts), one call after the other.
    sent = send_now(client, {d: document_request(d) | {"system": system} for d in sample})

    # We return, per document, read_result(): its first answer and what check() of validation/ found in it (partial() fills in the document's text).
    return {d: read_result(sent.results.get(d), partial(check, text=text_of(d))) for d in sample}


def passed(answers: dict[str, Answer]) -> list[str]:
    """The documents whose first answer is a record that passes the check."""
    return [d for d, got in answers.items() if got.record and not got.found]


def full_batch(system: str, documents: list[str], answers: dict[str, Answer]) -> dict[str, dict]:
    """{custom_id: request} for every document with this prompt, or {} while a sample still fails."""
    if not answers or len(passed(answers)) < len(answers):
        return {}
    return {d: document_request(d) | {"system": system} for d in documents}
