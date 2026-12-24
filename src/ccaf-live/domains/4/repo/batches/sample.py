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


def try_on_sample(client, system: str, sample: list[str] = SAMPLE) -> dict[str, Answer]:
    # Step 8: Use prompt refinement on a sample set before batch-processing large volumes.
    #
    #   A mistake in a new prompt would cost a whole batch, and up to a day before anyone sees it, then the resubmission costs again. A few documents sent now show in minutes whether the first answers pass, which is how you maximize first-pass success rates.
    #
    #   Good practice: try a new prompt on a few hard documents as normal calls before sending a big batch, and send the batch only when they all pass.
    #   Bad practice: trusting a changed prompt because it reads well and batching every document with it: a new mistake repeats in every answer you paid for.
    #
    #   So the new prompt goes first to SAMPLE, three hard documents, as ordinary calls, and full_batch() builds the batch only when all pass: try_on_sample(client, system, sample) returns their first answers.
    # send_now(client, requests) sends each sample document with the new system prompt, at the full price but only for three.
    sent = send_now(client, {d: document_request(d) | {"system": system} for d in sample})
    # read_result(result, check) gives each first answer with what check() of validation/ found wrong in it.
    return {d: read_result(sent.results.get(d), partial(check, text=text_of(d))) for d in sample}


def passed(answers: dict[str, Answer]) -> list[str]:
    """The documents whose first answer is a record that passes the check."""
    return [d for d, got in answers.items() if got.record and not got.found]


def full_batch(system: str, documents: list[str], answers: dict[str, Answer]) -> dict[str, dict]:
    """{custom_id: request} for every document with this prompt, or {} while a sample still fails."""
    if not answers or len(passed(answers)) < len(answers):
        return {}
    return {d: document_request(d) | {"system": system} for d in documents}
