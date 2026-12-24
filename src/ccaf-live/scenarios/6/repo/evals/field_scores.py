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
        # Step 3: Run each prompt on the same documents, tool and instructions.
        #   Why: only the examples differ, so they explain any change.
        #   - Answers vary from run to run: one small change proves little.
        #   - A real comparison needs more documents and repeats.
        scores[name] = {doc_id: score_one(client, build(read_document(doc_id)), doc_id) for doc_id in TEST_SET}
        log(f"\n[3] {name}")

        # Step 4: Compare with the labels field by field, per format.
        #   Why: it tells you what the next example should show.
        #   - One overall percentage would not.
        for doc_id, wrong in scores[name].items():
            log(f"[4]   {TEST_SET[doc_id]:<8} {doc_id:<10} wrong: {', '.join(wrong) or '-'}")
    return scores
