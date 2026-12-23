"""
S6.6 · Confidence routing, human review and the ledger
Domain 5 · Context Management & Reliability (15%)

WHAT THE EXAM TESTS
  - Ask for a confidence per field, then set the thresholds from
    documents people have already checked.
  - Look at accuracy per document type AND field before you automate. A
    good average can hide one bad corner.
  - Send low-confidence and contradictory records to a person. Keep
    checking a stratified random sample of the accepted ones (some of
    each type), to catch new kinds of error.

KEY IDEAS
  - A weak segment needs a HIGHER threshold: more of it goes to review,
    not less.
  - Distractor: "92% of all values are right, so automate everything".
    Wrong: the receipt totals behind that average are right only 73% of
    the time.
  - Distractor: "accept every value with a confidence above 0.9". Wrong:
    0.95 from a model is not "95% right" until you have compared it with
    checked data.
  - Distractor: "accepted records need no more checks". Wrong: a new
    layout can go wrong with high confidence, and only a sample shows
    it.

RUN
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
        # Step 4: Two kinds of reasons send a record to a person. The checks of S6.4 still find something, such as
        # lines that contradict the total: that counts however high the confidence is. Or Claude is not sure enough.
        reasons = done.problems + (reasons_to_review(done.record, self.limits) if done.record else [])
        if reasons:
            self.log("[4]   to a person:" + "".join(f"\n        - {reason}" for reason in reasons))
            self.queue.append({"doc_id": doc_id, "reasons": reasons, "record": done.record, "source": source})
            return

        # Step 5: Accepted, but still check some of each document type: stratified random sampling, in exam words.
        # Without it, nobody would notice a new layout going wrong with high confidence. This takes the 1st, 11th,
        # 21st... so the output repeats. In real use pick at random, for example random.random() < 0.1.
        doc_type = done.record["doc_type"]
        self.accepted[doc_type] = self.accepted.get(doc_type, 0) + 1
        sampled = self.accepted[doc_type] % SAMPLE_EVERY == 1
        if sampled:
            self.samples.append({"doc_id": doc_id, "record": done.record, "source": source})
        self.log(f"[5]   accepted{f', and sampled for a check (1 in {SAMPLE_EVERY})' if sampled else ''}")
        self.log(f"[6]   ledger: {self.ledger.post(done.record)}")


def process(client, router: Router, doc_id: str, source: str, record: dict | None = None,
            max_retries: int = MAX_RETRIES) -> Checked:
    """The one path every document takes: extract, check, retry, route, then the ledger or a person. A night's batch
    (S6.5) has made the first `record` already."""
    # Step 3: Extract, check and retry as in S6.4, with a confidence for each field that matters. One number for
    # the whole record would not tell the reviewer where to look.
    done = extract_checked(client, source, [CONFIDENT_TOOL], record, max_retries)
    router.log(f"\n[3] {doc_id}: {done.outcome}")
    if done.record:
        router.log(f"[3]   sure: {', '.join(f'{name} {sure}' for name, sure in done.record['confidence'].items())}")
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
