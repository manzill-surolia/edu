"""5D.04 · Routing Low-Confidence Output Through a Review Queue

Problem: Low-confidence extractions need a human check, but reviewer time is short
and reviewers leave for meetings. Without structure the riskiest items wait behind
trivial ones, decisions go unrecorded so nothing is learned from them, and an item
can wait forever or ship without anyone seeing it.

Solution: Low-confidence extractions wait in a priority queue: high stakes first,
then the least confident. A reviewer has one action surface, decide(): approve,
edit or reject, always with a reason. Every decision becomes a feedback record:
edits are new eval cases, rejects are failure cases, and approval rates per
confidence band show calibration. Bypass policies keep latency bounded: low-stakes
items past their SLA are released and flagged for a later audit, high-stakes items
page on-call, and an emergency bypass is logged.

Flow:
  Enqueue: low-confidence item -> priority from stakes, confidence
  Review:  pop the next item -> approve, edit or reject with a reason ↺
  Bypass:  logged emergency bypass -> late low-stakes ship, flagged -> late high-stakes page on-call
  Learn:   approval rate per band -> edits become eval cases -> rejects become failure cases

Run: python 5D.04.py (offline, standard library only).
"""

# Standard library only: heapq is the priority queue, json prints the audit trail,
# dataclass and field define a queued item.
import heapq
import json
from dataclasses import dataclass, field

SLA_MINUTES = {"low": 60, "high": 240}  # how long an item may wait for a reviewer


# One extraction waiting for review. order=True with compare=False on every other
# field means items are ordered by priority alone.
@dataclass(order=True)
class Item:
    priority: float  # smaller pops first
    id: str = field(compare=False)
    values: dict = field(compare=False)  # the extracted fields
    confidence: float = field(compare=False)
    stakes: str = field(compare=False)  # "low" | "high"
    queued_at: int = field(compare=False)  # minutes on the demo clock
    status: str = field(default="pending", compare=False)  # then a decision or bypass


# The review queue: a heap of pending items, plus the feedback and audit logs.
class ReviewQueue:
    def __init__(self) -> None:
        self.heap: list[Item] = []  # items in priority order
        self.items: dict[str, Item] = {}  # id -> item, for lookups and bypasses
        self.feedback: list[dict] = []  # FEEDBACK LOOP: input for evals and prompts
        self.audit: list[dict] = []  # every bypass, for the later audit

    # Steps 1-2: adds a low-confidence extraction with its priority.
    def enqueue(self, id: str, values: dict, confidence: float, stakes: str,
                now: int) -> None:
        # PRIORITY: high stakes first, then the least confident (heapq pops smallest).
        priority = (0 if stakes == "high" else 1) + confidence
        item = Item(priority, id, values, confidence, stakes, now)
        self.items[id] = item  # kept by id for lookups and bypasses
        heapq.heappush(self.heap, item)

    # Step 3: pops the most urgent item that is still pending.
    def next(self) -> Item | None:
        while self.heap:
            item = heapq.heappop(self.heap)
            if item.status == "pending":  # skip items a bypass already released
                return item
        return None  # nothing left to review

    # Step 4: the only way a review ends.
    def decide(self, item: Item, action: str, reviewer: str, reason: str,
               edits: dict | None = None) -> dict:
        """THE SINGLE ACTION SURFACE: every review ends here, in one of three ways."""
        # Three guards: a known action, a reason, and edits only when editing.
        if action not in ("approve", "edit", "reject"):
            raise ValueError(f"unknown action {action!r}")
        if not reason.strip():  # a decision with no reason teaches nothing
            raise ValueError("every decision needs a reason")
        if (action == "edit") != bool(edits):
            raise ValueError("edit needs edits; approve and reject take none")
        # The values after review: edits applied; a reject has none.
        after = {**item.values, **(edits or {})} if action != "reject" else None
        item.status = action
        # Every decision becomes a feedback record: before, after and why.
        record = {"id": item.id, "action": action, "reviewer": reviewer,
                  "reason": reason, "confidence": item.confidence,
                  "before": item.values, "after": after}
        self.feedback.append(record)  # FEEDBACK LOOP
        return record

    # Steps 6-7: applies the SLA to every pending item that has waited too long.
    def apply_bypass(self, now: int) -> None:
        """SLA BYPASS: nothing waits forever, and nothing high-stakes ships unseen."""
        for item in self.items.values():
            waited = now - item.queued_at  # minutes in the queue so far
            # Only pending items past their SLA are affected.
            if item.status != "pending" or waited <= SLA_MINUTES[item.stakes]:
                continue
            if item.stakes == "low":
                item.status = "released_unreviewed"  # Step 6: ships now, audited later
            else:
                item.status = "paged_on_call"  # Step 7: escalates; never auto-released
            self.audit.append({"id": item.id, "event": item.status, "waited": waited})

    # Step 5: lets one named person skip review for one item, with a reason.
    def emergency_bypass(self, id: str, by: str, reason: str) -> None:
        """EMERGENCY: allowed, but only with a name and a reason, and always audited."""
        if not reason.strip():
            raise ValueError("an emergency bypass needs a reason")
        self.items[id].status = "bypassed"  # out of the queue
        self.audit.append({"id": id, "event": "emergency_bypass", "by": by,
                           "reason": reason, "post_review": True})  # reviewed afterwards


# Steps 8-10: turns the decisions into calibration signals and new test cases.
def learning_report(feedback: list[dict]) -> None:
    print("\nWhat the decisions teach:")
    # Step 8: how often each confidence band was approved untouched.
    for band, lo, hi in (("<0.70", 0, 0.7), ("0.70-0.85", 0.7, 0.85)):
        in_band = [f for f in feedback if lo <= f["confidence"] < hi]  # this band's decisions
        if in_band:
            ok = sum(f["action"] == "approve" for f in in_band) / len(in_band)
            print(f"  confidence {band}: approved as-is {ok:.0%} (calibration signal)")
    # Steps 9-10: edits and rejects become test cases.
    for f in feedback:
        if f["action"] == "edit":  # Step 9: the corrected values are the expected output
            print(f"  new eval case {f['id']}: expected {f['after']}")
        if f["action"] == "reject":  # Step 10: an input the pipeline got wrong
            print(f"  failure case {f['id']}: {f['reason']}")


# Demo: queue seven invoices, review three, then let five hours pass.
if __name__ == "__main__":
    q = ReviewQueue()
    # Step 1: seven low-confidence extractions arrive: (id, values, confidence, stakes).
    for id, values, conf, stakes in [
        ("inv-101", {"total": 1840.00, "due": "2026-10-30"}, 0.62, "low"),
        ("inv-102", {"total": 48250.00, "due": "2026-11-15"}, 0.81, "high"),  # high stakes
        ("inv-103", {"total": 96.40, "due": "2026-10-09"}, 0.55, "low"),
        ("inv-104", {"total": 12900.00, "due": None}, 0.48, "high"),  # no due date found
        ("inv-105", {"total": 310.00, "due": "2026-10-21"}, 0.84, "low"),
        ("inv-106", {"total": 75000.00, "due": "2026-12-01"}, 0.79, "high"),  # biggest total
        ("inv-107", {"total": 22480.00, "due": "2026-11-02"}, 0.83, "high"),
    ]:
        q.enqueue(id, values, conf, stakes, now=0)

    # What the reviewer finds when they open each item (keyed by id).
    findings = {
        "inv-104": ("edit", "due date is in the payment terms, not the header",
                    {"due": "2026-11-28"}),  # the corrected value
        "inv-106": ("approve", "total and date match the purchase order", None),  # as-is
        "inv-102": ("reject", "the scan is a credit note, not an invoice", None),  # wrong doc
    }
    # Steps 3-4: three reviews in priority order, then the reviewer leaves ↺.
    print("The reviewer works the queue in priority order, then leaves for a meeting:")
    for _ in findings:
        item = q.next()  # Step 3: the most urgent pending item
        action, reason, edits = findings[item.id]
        q.decide(item, action, "r.okafor", reason, edits)  # Step 4: decide, with a reason
        print(f"  {item.id} ({item.stakes}, conf {item.confidence:.2f}) -> {action}")

    # Step 5: an emergency bypass, with a name and a reason, goes in the audit trail.
    q.emergency_bypass("inv-105", by="ops-lead", reason="vendor payment run at 17:00")
    q.apply_bypass(now=300)  # five hours later: steps 6-7 for items past their SLA
    # Every item's final status, then the trail of everything that skipped review.
    print("\nFive hours later:")
    for item in q.items.values():
        print(f"  {item.id}: {item.status}")
    print("\nAudit trail:")  # bypasses and releases, kept for the later audit
    for entry in q.audit:
        print("  " + json.dumps(entry))
    learning_report(q.feedback)  # Steps 8-10
