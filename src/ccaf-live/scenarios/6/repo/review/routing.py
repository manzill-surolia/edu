"""
Route each record to the ledger or to a person, by checks and confidence.

Thresholds come from checked data (review/calibration.py).
  - A record that fails a check, or is not sure enough, goes to a person.
  - Accepted records are posted (downstream/ledger.py); some are sampled.

Run:
  python -m review.routing          scripted replies, no key needed
  python -m review.routing --live   real Claude, with your key
"""

from __future__ import annotations

from downstream.ledger import Ledger
from extraction.extract import quiet
from schemas.tools import CONFIDENT_TOOL, GATED
from validation.retry import MAX_RETRIES, Checked, extract_checked

SAMPLE_EVERY = 10  # check 1 in 10 accepted records of each type


def reasons_to_review(record: dict, limits: dict) -> list[str]:
    """Where Claude is less sure than this segment's threshold, and what is null, unclear or other."""
    reasons = []
    for field in GATED:
        limit, sure = limits.get((record["doc_type"], field)), record["confidence"][field]
        if record[field] is None:
            reasons.append(f"{field} is null")
        elif limit is None or not limit <= sure <= 1:
            reasons.append(f"{field} {sure} (needs {limit or 'a person'})")
    if record["currency"] in ("unclear", "other"):
        reasons.append(f"currency is {record['currency']}")
    return reasons


class Router:
    """Sends each checked record to the ledger or to the review queue."""

    def __init__(self, limits: dict, ledger: Ledger, log=quiet):
        self.limits, self.ledger, self.log = limits, ledger, log
        self.accepted: dict[str, int] = {}  # per document type
        self.queue: list[dict] = []  # what a person gets: the reasons, the record and the source next to each other
        self.samples: list[dict] = []  # already posted, but a person still compares these with their source

    def route(self, doc_id: str, done: Checked, source: str) -> None:
        # Step 4: Route extractions with low model confidence or ambiguous/contradictory source documents to human review.
        #
        #   A failed check counts however high the confidence is: OT-530's lines contradict its own total, though Claude is 0.97 sure of it. And a value below the threshold for its document type and field needs a person too: MC-2207's total is 0.93, where a receipt's total needs 0.96.
        #
        #   Good practice: send a record to a person when a code check fails, whatever confidence Claude gives, or when a field falls below its measured threshold.
        #   Bad practice: trusting a record because Claude says it is 0.97 sure: a total that its own lines contradict still goes straight to the ledger.
        #
        #   So the reasons are the problems the checks left, plus each field Claude isn't sure enough of, and any reason at all sends the record to a person: route(doc_id, done, source) of the Router does it.
        # done.problems are what the checks left; reasons_to_review(record, limits) adds each GATED field below its threshold or null, and an unclear or other currency.
        reasons = done.problems + (reasons_to_review(done.record, self.limits) if done.record else [])
        # The queue gets the reasons, the record and its source side by side, so a person sees at once where to look.
        if reasons:
            self.log("[4]   to a person:" + "".join(f"\n        - {reason}" for reason in reasons))
            self.queue.append({"doc_id": doc_id, "reasons": reasons, "record": done.record, "source": source})
            return

        # Step 5: Keep stratified random sampling of high-confidence extractions: some of each document type.
        #
        #   A new supplier's layout can go wrong with high confidence, and nobody would notice, because those records never reach a person. So a few accepted records of each type are compared with their source after all: that measures the error rate and finds new kinds of mistake.
        #
        #   Good practice: have a person check a random sample of the records that passed, some of each type, because confident mistakes would otherwise never be seen.
        #   Bad practice: reviewing only low-confidence records: you never learn the error rate of the rest, and a new layout read wrong with high confidence goes unnoticed.
        #
        #   So the router counts the accepted records of each type and sets 1 in SAMPLE_EVERY (10) aside for a person, then posts every accepted record: route(doc_id, done, source) of the Router does it.
        # Count the accepted records per doc_type, so that each type is sampled on its own.
        doc_type = done.record["doc_type"]
        self.accepted[doc_type] = self.accepted.get(doc_type, 0) + 1
        # Here the 1st, 11th, 21st... of each type is sampled, so the output repeats; in real use pick at random: random.random() < 0.1.
        sampled = self.accepted[doc_type] % SAMPLE_EVERY == 1
        # A sampled record is still posted, but a person also compares it with its source.
        if sampled:
            self.samples.append({"doc_id": doc_id, "record": done.record, "source": source})
        self.log(f"[5]   accepted{f', and sampled for a check (1 in {SAMPLE_EVERY})' if sampled else ''}")
        # self.ledger.post(record) posts the accepted record (downstream/ledger.py).
        self.log(f"[6]   ledger: {self.ledger.post(done.record)}")


def process(client, router: Router, doc_id: str, source: str, record: dict | None = None,
            max_retries: int = MAX_RETRIES) -> Checked:
    """The one path every document takes.

    Extract, check, retry, route, then the ledger or a person.
    A night's batch (batch/nightly.py) has made the first `record` already.
    """
    # Step 3: Extract, check and retry, with the model giving field-level confidence scores for the key fields.
    #
    #   One confidence for the whole record wouldn't tell a reviewer where to look. With one each for the vendor, the document number and the total, the fields where a mistake pays the wrong person or amount, a reviewer sees which value Claude was unsure of.
    #
    #   Good practice: ask Claude for a confidence on each key field, not one for the whole record, so a reviewer knows which value to check first.
    #   Bad practice: one confidence for the whole record: a doubtful total hides behind a sure vendor, and the reviewer has to recheck every field.
    #
    #   So every document takes this one path, with CONFIDENT_TOOL and the checks and retries of validation/retry.py: process(client, router, doc_id, source, record, max_retries) runs it.
    # extract_checked(client, source, [CONFIDENT_TOOL], record, max_retries) extracts (unless a night's batch brought the record), checks and retries.
    done = extract_checked(client, source, [CONFIDENT_TOOL], record, max_retries)
    # The log shows the outcome and, when there is a record, how sure Claude is of each GATED field.
    router.log(f"\n[3] {doc_id}: {done.outcome}")
    if done.record:
        router.log(f"[3]   sure: {', '.join(f'{name} {sure}' for name, sure in done.record['confidence'].items())}")
    # router.route(doc_id, done, source) sends it on, to the ledger or to a person.
    router.route(doc_id, done, source)
    return done


def main() -> None:
    from claude_env import get_client
    from demo.review_replies import DOCS, SCRIPT
    from documents.reader import read_document
    from explain import explained
    from review.calibration import calibrate, load_log

    say = explained({
        1: "These are values people have already checked. The average hides a weak corner; the split by type and field shows it.",
        2: "From this confidence up, checked values were right often enough. Each field has its own, because some are harder.",
        3: "New documents are extracted and checked. Claude says per field how sure it is, so a person knows where to look.",
        4: "A person decides when a check still fails, however sure Claude is, or when Claude is not sure enough of a value.",
        5: "Good enough to post without a person. Some of each type are still checked: high confidence can be wrong too.",
        6: "Each record is posted under its vendor and number. A second copy with the same two is skipped, not paid again.",
    })
    client = get_client(SCRIPT)
    router = Router(calibrate(load_log(), log=say), Ledger(), log=say)
    for doc_id in DOCS:
        process(client, router, doc_id, read_document(doc_id))

    print(f"\nin the ledger: {len(router.ledger.entries)}   waiting for a person: {len(router.queue)}")
    print(f"sampled, to compare with the source: {', '.join(s['doc_id'] for s in router.samples) or 'none'}")
    print("What people find in both belongs in review_log.csv:\nthe next thresholds are worked out from it.")


if __name__ == "__main__":
    main()
