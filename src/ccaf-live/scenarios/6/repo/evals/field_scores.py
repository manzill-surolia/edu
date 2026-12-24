"""
Score prompts against the labels: which field is wrong, in which format?

  - extraction/few_shot.py compares the plain and the few-shot prompt.
  - The right answers are in evals/labels.json.
"""

from __future__ import annotations

from documents.reader import read_document
from evals.labels import label
from extraction.extract import NoRecord, extract, quiet

TEST_SET = {"TW-1128": "email", "HH-005518": "receipt", "KB-2041": "table"}  # document id -> its format
VALUES = ("doc_type", "document_number", "issue_date", "due_date", "po_number", "currency", "tax", "total")


def comparable(record: dict) -> dict:
    """What we score. Free wording (line descriptions, capital letters) is left out: only values count."""
    return {name: record[name] for name in VALUES} | {
        "vendor": record["vendor"].lower(),
        "lines": [(line["quantity"], line["unit_price"], line["amount"]) for line in record["lines"]]}


def wrong_fields(found: dict, right: dict) -> list[str]:
    a, b = comparable(found), comparable(right)
    return [name for name in b if a[name] != b[name]]


def score_one(client, content: str, doc_id: str) -> list[str]:
    try:
        return wrong_fields(extract(client, content), label(doc_id))
    except NoRecord as why:
        return [f"everything ({why})"]


# We define compare(): it gives {prompt name: {document id: wrong fields}}; prompts maps a name to the function that builds the request.
def compare(client, prompts: dict, log=quiet) -> dict[str, dict[str, list[str]]]:
    # We start an empty dict scores, for each prompt's results.
    scores = {}

    # We go through each prompt's name and its build function.
    for name, build in prompts.items():
        #   Good practice: compare prompts on the same inputs, tool and instructions, changing one thing only, and repeat the runs, because the model's answers vary.

        #   Bad practice: judging a prompt from one run on a few documents, or with other changes mixed in: you can't tell what made the difference, or if it was chance.

        # Step 3:

        # For each document in TEST_SET, build(read_document(doc_id)) makes the request text and score_one() gives its wrong fields (the braces are a short for loop).
        scores[name] = {doc_id: score_one(client, build(read_document(doc_id)), doc_id) for doc_id in TEST_SET}

        # We log the prompt's name under an empty line.
        log(f"\n[3] {name}")

        #   Good practice: score the model's output field by field against answers a person wrote, per input format, so the wrong fields show what the next example must teach.

        #   Bad practice: counting only how many documents came out wrong: you can't see which fields fail on which format, so you can't tell what example to add.

        # Step 4:

        # For each document we log its format from TEST_SET, its id and its wrong fields, or "-" when none is wrong (join gives "" for an empty list).
        for doc_id, wrong in scores[name].items():
            log(f"[4]   {TEST_SET[doc_id]:<8} {doc_id:<10} wrong: {', '.join(wrong) or '-'}")

    # We return the scores of every prompt.
    return scores
