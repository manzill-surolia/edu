"""
S6.3 · Few-shot examples: one worked example per document format
Scenario 6 · Structured Data Extraction

WHAT THE EXAM TESTS
  - When instructions alone give uneven results across layouts, add 2-4 worked examples.
  - Each example shows a different format, and why the answer is what it is, so Claude can apply the same
    judgement to a layout it has not seen.
  - Measure: score both prompts, field by field, on documents a person has labelled.

EXAM TRAP
  Adding more examples of the format that already works, or using a test document as an example. The first
  teaches nothing new. The second makes the score meaningless.

RUN
  python 03_few_shot.py          scripted replies, no key needed
  python 03_few_shot.py --live   real Claude, with the key in your .env file
"""

from __future__ import annotations

import json

from claude_env import LIVE, get_client, reply, tool_use
from documents import DOCUMENTS, label
from extractor import as_document, extract


def record(doc_type, vendor, number, issued, due, po, currency, lines, tax, total) -> dict:
    keys = ("description", "quantity", "unit_price", "amount")
    return {"doc_type": doc_type, "doc_type_detail": None, "vendor": vendor, "document_number": number,
            "issue_date": issued, "due_date": due, "po_number": po, "currency": currency,
            "lines": [dict(zip(keys, line)) for line in lines], "tax": tax, "total": total}


# Step 1: One example per format, each picked for something that is hard to put in a rule: amounts inside a
# sentence, a till line with "@", a table with a discount row. "why" gives the reasoning to copy.
EXAMPLES = [
    {"format": "email", "shows": "amounts inside a sentence, no invoice number",
     "why": "The sent date is the issue date. Each item in the sentence is a line. No number is given, so null.",
     "document": "From: Joe, Alder Gardening\nSent: 3 October 2026\nTwo hedge trims at 40 pounds each and 15 for green "
                 "waste, 95 pounds in total. Please pay by the end of October.",
     "record": record("invoice", "Alder Gardening", None, "2026-10-03", "2026-10-31", None, "GBP",
                      [("Hedge trim", 2, 40.0, 80.0), ("Green waste", 1, 15.0, 15.0)], None, 95.0)},
    {"format": "receipt", "shows": "quantity @ price on one line, bare $",
     "why": "'3 x ... @ 1.20' is quantity and unit price; the right-hand number is the amount. A bare $ is unclear.",
     "document": "CORNER CAFE\n06 Oct 2026 08:15  #7741\n3 x Coffee @ 1.20      3.60\nTOTAL                 $3.60",
     "record": record("receipt", "Corner Cafe", "7741", "2026-10-06", None, None, "unclear",
                      [("Coffee", 3, 1.2, 3.6)], None, 3.6)},
    {"format": "table", "shows": "a discount row",
     "why": "A discount row is a line with a negative amount, so the lines still add up to the total.",
     "document": "RIVET & CO   Invoice R-88   Date 2026-10-09   Due 2026-11-08   PO 7655\n"
                 "Item      Qty  Unit   Amount\nBolt M8   100  0.10    10.00\nDiscount               -1.00\nTOTAL EUR  9.00",
     "record": record("invoice", "Rivet & Co", "R-88", "2026-10-09", "2026-11-08", "7655", "EUR",
                      [("Bolt M8", 100, 0.1, 10.0), ("Discount", None, None, -1.0)], None, 9.0)},
]
TESTS = {"TW-1128": "email", "HH-005518": "receipt", "KB-2041": "table"}


def with_examples(document: str) -> str:
    # Step 2: Examples go in their own tags, apart from the document, so their numbers are not mistaken for
    # its content. They show the record as the tool should receive it.
    shots = "\n".join(f"<example>\n<document>\n{e['document']}\n</document>\n<why>{e['why']}</why>\n"
                      f"<record>{json.dumps(e['record'])}</record>\n</example>" for e in EXAMPLES)
    return f"<examples>\n{shots}\n</examples>\n\n{as_document(document)}"


def comparable(found: dict) -> dict:
    """What we score. Free wording (line descriptions, capital letters) is left out: only values count."""
    values = {k: found[k] for k in ("doc_type", "document_number", "issue_date", "due_date", "po_number", "currency", "tax", "total")}
    return values | {"vendor": found["vendor"].lower(),
                     "lines": [(line["quantity"], line["unit_price"], line["amount"]) for line in found["lines"]]}


def wrong_fields(found: dict, right: dict) -> list[str]:
    a, b = comparable(found), comparable(right)
    return [name for name in b if a[name] != b[name]]


# Scripted Claude: first the three replies without examples, then the three with them. The mistakes are typical
# ones, written by hand so the scoring has something to find.
ONE_LUMP = [{"description": "November cleaning", "quantity": 1, "unit_price": 375.0, "amount": 375.0}]
NO_QUANTITY = [{"description": "2 x Masking tape", "quantity": 1, "unit_price": 5.0, "amount": 5.0},
               {"description": "Paint roller", "quantity": 1, "unit_price": 6.75, "amount": 6.75}]
REPLIES = [label("TW-1128", issue_date=None, lines=ONE_LUMP), label("HH-005518", currency="USD", lines=NO_QUANTITY),
           label("KB-2041")] + [label(doc_id) for doc_id in TESTS]
SCRIPT = [reply("tool_use", tool_use(f"t{i}", "record_document", r)) for i, r in enumerate(REPLIES, 1)]

if __name__ == "__main__":
    for e in EXAMPLES:
        print(f"[1] {e['format']:<8} {e['shows']}")
    missing = set(TESTS.values()) - {e["format"] for e in EXAMPLES}
    leaked = {DOCUMENTS[d] for d in TESTS} & {e["document"] for e in EXAMPLES}
    print(f"[2] {len(EXAMPLES)} examples; formats not covered: {len(missing)}; test documents used: {len(leaked)}")

    claude = get_client(SCRIPT)
    for name, build in (("without examples", as_document), ("with examples", with_examples)):
        # Step 3: Same documents, same tool, same instructions: only the examples differ. Claude's answers also
        # vary from run to run, so one small change proves little. A real comparison needs more documents and repeats.
        results = {doc_id: extract(claude, build(DOCUMENTS[doc_id])) for doc_id in TESTS}
        print(f"\n[3] {name}")

        # Step 4: Compare with the labels field by field. "Which field, in which format" tells you what the
        # next example should show. One overall percentage would not.
        errors = {doc_id: wrong_fields(found, label(doc_id)) for doc_id, found in results.items()}
        for doc_id, wrong in errors.items():
            print(f"[4]   {TESTS[doc_id]:<8} {doc_id:<10} wrong: {', '.join(wrong) or '-'}")

    if not LIVE:
        print("\nThese replies are scripted: they show how the scoring\nworks, not how much examples help. --live compares real\nreplies, but three documents are too few to prove it.")
