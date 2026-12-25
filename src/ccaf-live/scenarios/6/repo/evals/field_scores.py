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

# One prompt's scores: each document id -> the names of its wrong fields.
DocumentScores = dict[str, list[str]]

# Every prompt's scores: each prompt's name -> its DocumentScores.
PromptScores = dict[str, DocumentScores]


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


# compare(): scores each prompt on the same documents, field by field.
#   def compare(...)  makes a function with this name; main() in
#                     extraction/few_shot.py calls it
#   client            the connection to the model
#   prompts: dict     input: a prompt's name -> the function that builds
#                     its request: {"without examples": as_document,
#                     "with examples": with_examples}
#   log=quiet         where the log goes; quiet writes it nowhere
#   -> PromptScores   returns each prompt's name -> {document id: the
#                     names of its wrong fields}
def compare(client, prompts: dict, log=quiet) -> PromptScores:
    # We start an empty dict scores, for each prompt's results.
    scores = {}

    # We go through each prompt's name and its build function (prompts.items() gives both).
    for name, build in prompts.items():
        #   Good practice: compare prompts on the same inputs, tool and instructions, changing one thing only, and repeat the runs, because the model's answers vary.

        #   Bad practice: judging a prompt from one run on a few documents, or with other changes mixed in: you can't tell what made the difference, or if it was chance.

        # Step 3:

        # We start an empty dict for this prompt's scores: each document id -> its wrong fields.
        prompt_scores = {}

        # We go through each document id of TEST_SET, in its order: "TW-1128", "HH-005518", "KB-2041".
        for doc_id in TEST_SET:
            # We read the document's text from documents/inbox/ with read_document().
            document_text = read_document(doc_id)

            # build() turns that text into this prompt's request; only build differs between the prompts.
            request = build(document_text)

            # score_one() sends the request to the model, compares its record with the label in evals/labels.json and gives back the names of the wrong fields.
            prompt_scores[doc_id] = score_one(client, request, doc_id)

        # We keep this prompt's scores in scores, under the prompt's name.
        scores[name] = prompt_scores

        # We log the prompt's name under an empty line ("\n").
        log(f"\n[3] {name}")

        #   Good practice: score the model's output field by field against answers a person wrote, per input format, so the wrong fields show what the next example must teach.

        #   Bad practice: counting only how many documents came out wrong: you can't see which fields fail on which format, so you can't tell what example to add.

        # Step 4:

        # We go through each document id with its wrong fields (.items() gives both).
        for doc_id, wrong in scores[name].items():
            # We join the names of the wrong fields with commas: "issue_date, lines".
            wrong_text = ", ".join(wrong)

            # If no field is wrong, join gave "", so we write "-" instead, which reads as "none wrong" in the log.
            if not wrong_text:
                wrong_text = "-"

            # We log the document's format, its id and its wrong fields: "[4]   email    TW-1128    wrong: -".
            #   {TEST_SET[doc_id]:<8}  the format, "email", 8 places wide
            #   {doc_id:<10}           the id, "TW-1128", 10 places wide
            #   {wrong_text}           the wrong fields, or "-"
            log(f"[4]   {TEST_SET[doc_id]:<8} {doc_id:<10} wrong: {wrong_text}")

    # We return the scores of every prompt.
    return scores
