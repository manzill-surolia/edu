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

    #   Good practice: send a record to a person when a code check fails, whatever confidence the model gives, or when a field falls below its measured threshold.

    #   Bad practice: trusting a record because the model says it is 0.97 sure: a total that its own lines contradict still goes straight to the ledger.

    # route(): sends one checked document to a person or to the ledger.
    #   def route(...)  makes a function with this name; process() below
    #                   runs it as router.route(doc_id, done, source)
    #   self            the Router object it works on
    #   doc_id: str     input: the document's id, "MC-2207"
    #   done: Checked   input: the record after the checks, its outcome
    #                   and what is still wrong
    #   source: str     input: the document's text, for a person to read
    #   -> None         returns nothing: it adds to self.queue, or posts
    #                   the record to self.ledger
    def route(self, doc_id: str, done: Checked, source: str) -> None:
        # Step 4:

        # If there is a record, reasons_to_review() gives the reasons in it: a GATED field that is null, has no threshold or is below it, or a currency that is unclear or other.
        if done.record:
            record_reasons = reasons_to_review(done.record, self.limits)
        else:
            # If not, there are no such reasons: an empty list.
            record_reasons = []

        # The reasons are the checks' problems plus those reasons; a failed check counts, however sure the model is.
        reasons = done.problems + record_reasons

        # If there is any reason, a person takes the document.
        if reasons:
            # We start an empty list, reason_lines, for the lines of the log.
            reason_lines = []

            # We go through the reasons, in their order.
            for reason in reasons:
                # We append one line for the reason, on a new line and indented: "- total 0.93 (needs 0.96)".
                reason_lines.append(f"\n        - {reason}")

            # We log each reason on its own line under "to a person" ("".join glues the lines together).
            self.log("[4]   to a person:" + "".join(reason_lines))

            # The queue gets the reasons, the record and its source side by side, so a person sees at once where to look.
            #   self.queue.append({...})  adds one dict at the queue's end
            #   "reasons": reasons        why a person looks: ["total ..."]
            #   "source": source          the document's text, next to it
            self.queue.append({"doc_id": doc_id, "reasons": reasons, "record": done.record, "source": source})

            # The decision: return stops here, so a record with a reason is never posted.
            return

        #   Good practice: have a person check a random sample of the records that passed, some of each type, because confident mistakes would otherwise never be seen.

        #   Bad practice: reviewing only low-confidence records: you never learn the error rate of the rest, and a new layout read wrong with high confidence goes unnoticed.

        # Step 5:

        # We read the record's document type.
        doc_type = done.record["doc_type"]

        # We count one more accepted record of this type.
        #   self.accepted.get(doc_type, 0)  how many so far; 0 for the first
        #   ... + 1                         one more: this record
        self.accepted[doc_type] = self.accepted.get(doc_type, 0) + 1

        # Here the 1st, 11th, 21st... of each type is sampled, so the output repeats; in real use pick at random: random.random() < 0.1.
        #   self.accepted[doc_type]  how many of this type so far: 1
        #   % SAMPLE_EVERY           the remainder after dividing by 10
        #   == 1                     True for the 1st, 11th, 21st ...
        sampled = self.accepted[doc_type] % SAMPLE_EVERY == 1

        # A sampled record is still posted, but a person also compares it with its source.
        if sampled:
            self.samples.append({"doc_id": doc_id, "record": done.record, "source": source})

        # If it was sampled, the log's note says that a person checks it too (1 in SAMPLE_EVERY).
        if sampled:
            sample_note = f", and sampled for a check (1 in {SAMPLE_EVERY})"
        else:
            # If not, the note is empty.
            sample_note = ""

        # We log that it was accepted, with the note: "accepted, and sampled for a check (1 in 10)".
        self.log(f"[5]   accepted{sample_note}")

        # self.ledger.post(done.record) posts the accepted record (downstream/ledger.py) and says what it did: "posted 174.60 GBP".
        posted = self.ledger.post(done.record)

        # We log what the ledger said.
        self.log(f"[6]   ledger: {posted}")


#   Good practice: ask the model for a confidence on each key field, not one for the whole record, so a reviewer knows which value to check first.

#   Bad practice: one confidence for the whole record: a doubtful total hides behind a sure vendor, and the reviewer has to recheck every field.

# process(): the one path every document takes: extract, check, retry, route.
#   def process(...)     makes a function with this name; main(), the
#                        tests and a night's batch (batch/nightly.py)
#                        run it
#   client               the connection to the model
#   router: Router       input: the Router that sends the record on
#   doc_id: str          input: the document's id, "KB-2041"
#   source: str          input: the document's text, "KESTREL ..."
#   record: dict | None  input: a record a night's batch already
#                        brought, or None
#   = None               when it is left out: we extract one first
#   max_retries: int     input: the most retries it may send
#   = MAX_RETRIES        when it is left out: 2
#   -> Checked           returns the record after the checks, with its
#                        outcome: "passed the checks"
def process(client, router: Router, doc_id: str, source: str, record: dict | None = None,
            max_retries: int = MAX_RETRIES) -> Checked:
    # Step 3:

    # extract_checked() extracts with CONFIDENT_TOOL unless a record is given, checks it and retries up to max_retries times.
    #   [CONFIDENT_TOOL]  the tool that also asks for a confidence per field
    #   done              the Checked result: the record and its outcome
    done = extract_checked(client, source, [CONFIDENT_TOOL], record, max_retries)

    # We log the document's id and its outcome.
    router.log(f"\n[3] {doc_id}: {done.outcome}")

    # When there is a record, we also log how sure the model is of each GATED field.
    if done.record:
        # We start an empty list, sure_parts, for one "field number" text per field.
        sure_parts = []

        # We go through the record's confidences, a name and a number each: "vendor" and 0.99.
        for name, sure in done.record["confidence"].items():
            # We append the name and the number: "vendor 0.99".
            sure_parts.append(f"{name} {sure}")

        # We join them into one text with ", " between them (", ".join): "vendor 0.99, document_number 0.98, total 0.97".
        sure_text = ", ".join(sure_parts)

        # We log that line.
        router.log(f"[3]   sure: {sure_text}")

    # router.route(doc_id, done, source) sends it on, to the ledger or to a person.
    router.route(doc_id, done, source)

    # We return the Checked result.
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
