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

# try_on_sample(): tries a new prompt on a few documents, as ordinary calls.
#   def try_on_sample(...)      makes a function with this name
#   client                      the connection to the model
#   system: str                 input: the new prompt, as text
#   sample: list[str] = SAMPLE  input: the documents to try; the three
#                               of SAMPLE when it is left out
#   -> dict[str, Answer]        returns each document -> its first answer
def try_on_sample(client, system: str, sample: list[str] = SAMPLE) -> dict[str, Answer]:
    # Step 8:

    # send_now() sends one request for each document of the sample, with the new prompt, one call after the other.
    #   {d: ... for d in sample}  a short for loop that makes a dict: each
    #                             document's name -> its request
    #   document_request(d)       the usual request for document d
    #   | {"system": system}      a new dict: the same request, but with
    #                             the new prompt under "system"
    #   send_now(client, {...})   sends them as ordinary calls, right now
    sent = send_now(client, {d: document_request(d) | {"system": system} for d in sample})

    # We start an empty dict, answers: each document's name will lead to its first answer.
    answers = {}

    # We go through the documents of the sample, in order, with a for loop.
    for document in sample:
        # We take the document's result from sent.results with .get(), or None when it has none.
        result = sent.results.get(document)

        # text_of() gives the text of the document, as it came in.
        text = text_of(document)

        # partial() makes check() with one input, text, filled in already, so it checks the record against this document.
        check_with_text = partial(check, text=text)

        # read_result() reads the record out of the result and runs that check on it; the Answer goes into answers under the document's name.
        answers[document] = read_result(result, check_with_text)

    # We return each document's first answer, with what the check of validation/ found in it.
    return answers


def passed(answers: dict[str, Answer]) -> list[str]:
    """The documents whose first answer is a record that passes the check."""
    return [d for d, got in answers.items() if got.record and not got.found]


def full_batch(system: str, documents: list[str], answers: dict[str, Answer]) -> dict[str, dict]:
    """{custom_id: request} for every document with this prompt, or {} while a sample still fails."""
    if not answers or len(passed(answers)) < len(answers):
        return {}
    return {d: document_request(d) | {"system": system} for d in documents}
