"""For extraction/few_shot.py: three replies without examples, then three with them. The mistakes are typical ones,
written by hand so that the scoring has something to find."""

from demo.records import record_replies
from evals.field_scores import TEST_SET
from evals.labels import label

ONE_LUMP = [{"description": "November cleaning", "quantity": 1, "unit_price": 375.0, "amount": 375.0}]
NO_QUANTITY = [{"description": "2 x Masking tape", "quantity": 1, "unit_price": 5.0, "amount": 5.0},
               {"description": "Paint roller", "quantity": 1, "unit_price": 6.75, "amount": 6.75}]
SCRIPT = record_replies(
    label("TW-1128", issue_date=None, lines=ONE_LUMP), label("HH-005518", currency="USD", lines=NO_QUANTITY),
    label("KB-2041"),
    *(label(doc_id) for doc_id in TEST_SET))
