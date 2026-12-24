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


def compare(client, prompts: dict, log=quiet) -> dict[str, dict[str, list[str]]]:
    """{prompt name: {document id: wrong fields}}. `prompts` maps a name to the function that builds the request."""
    scores = {}
    for name, build in prompts.items():
        # Step 3: Measure the effectiveness of few-shot examples: run each prompt on the same documents, tool and instructions.
        #
        #   To know whether the examples help, everything else must stay the same: the same email, till slip and table (TW-1128, HH-005518, KB-2041), the same tool and the same instructions. Then any change comes from the examples. Answers vary from run to run, though, so a small change on three documents proves little: a real comparison needs more documents and repeats.
        #
        #   Good practice: compare prompts on the same inputs, tool and instructions, changing one thing only, and repeat the runs, because Claude's answers vary.
        #   Bad practice: judging a prompt from one run on a few documents, or with other changes mixed in: you can't tell what made the difference, or if it was chance.
        #
        #   So both prompts go through one loop over TEST_SET: compare(client, prompts, log) runs them, and score_one(client, content, doc_id) scores each document.
        # build(read_document(doc_id)) makes the request text for this prompt; score_one(client, content, doc_id) extracts it and lists the fields that differ from the label.
        scores[name] = {doc_id: score_one(client, build(read_document(doc_id)), doc_id) for doc_id in TEST_SET}
        log(f"\n[3] {name}")

        # Step 4: Compare with the labels field by field, per format, to catch empty/null extraction of required fields.
        #
        #   One overall score, such as "two of three documents wrong", says nothing about what to fix. Field by field it does: in this scripted run, without examples the email TW-1128 comes back with a null issue_date and its two lines as one lump of 375.0, and the till slip says USD for a bare "$".
        #
        #   Good practice: score Claude's output field by field against answers a person wrote, per input format, so the wrong fields show what the next example must teach.
        #   Bad practice: counting only how many documents came out wrong: you can't see which fields fail on which format, so you can't tell what example to add.
        #
        #   So each document's wrong fields are printed with its format, which shows what the next example should teach: wrong_fields(found, right) compares comparable(record) of the record and of its label in evals/labels.json.
        # One line per document: its format, its id and the fields that differ from what a person wrote.
        for doc_id, wrong in scores[name].items():
            log(f"[4]   {TEST_SET[doc_id]:<8} {doc_id:<10} wrong: {', '.join(wrong) or '-'}")
    return scores
