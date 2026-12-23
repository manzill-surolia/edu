"""
E3.5 · Confidence per field decides what a person checks
Domain 5 · Context Management & Reliability (15%)

WHAT THE EXAM TESTS
  - Ask for a confidence score per field, not one per document: a person
    then checks one value, not the whole paper.
  - A score is only the model's opinion until you compare it with
    labelled papers. Set thresholds from that.
  - Break accuracy down by document type AND field. A good overall
    number can hide one segment that is often wrong.
  - Stratified random sampling: keep checking some accepted values of
    every document type and field, high confidence included. It measures
    the error rate and finds new kinds of errors.

KEY IDEAS
  - Where no score separates right from wrong, a person checks that
    segment every time.
  - Distractor: "overall accuracy is over 90%, so accept everything from
    0.80 up". Wrong: where the model is confidently wrong, the wrong
    values pass straight through.
  - Distractor: "the model says 0.98, so the value is right". Wrong: a
    score nobody has compared with labels says nothing about how often
    it is right.
  - Distractor: "send the whole paper to a person if one field is
    doubtful". Wrong: people then re-check values that were fine, and
    the queue grows.

RUN
  python -m review.routing          80 papers, scripted replies, no key
  python -m review.routing --live   real Claude, 40 papers: 40 calls
"""

from __future__ import annotations

import random

from papers.corpus import KINDS
from review.accuracy import accuracy, by_segment, segment
from schemas.with_confidence import SCORED

TARGET = 0.95   # accuracy that accepted values must reach
MIN_LABELS = 5  # fewer accepted labels than this prove nothing. Use far more for real decisions


def threshold(rows: list[dict]) -> float | None:
    # Step 4: The lowest score at which the accepted labels reach the target. None means that no score separates
    # right from wrong here, so a person checks every value of this segment.
    for limit in sorted({r["confidence"] for r in rows}):
        accepted = [r for r in rows if r["confidence"] >= limit]
        if len(accepted) >= MIN_LABELS and accuracy(accepted) >= TARGET:
            return limit
    return None


def set_thresholds(rows: list[dict]) -> dict[tuple[str, str], float | None]:
    return {(kind, field): threshold(segment(rows, kind, field)) for kind in KINDS for field in SCORED}


def route(rows: list[dict], limits: dict) -> tuple[list[dict], list[dict]]:
    """The accepted values, and the ones a person checks."""
    accepted, queue = [], []
    # Step 5: Route papers that played no part in setting the thresholds. Each value goes its own way, so one
    # doubtful date does not hold up the rest of the record.
    for r in rows:
        limit = limits[r["kind"], r["field"]]
        (accepted if limit is not None and r["confidence"] >= limit else queue).append(r)
    return accepted, queue


def measure(accepted: list[dict]) -> tuple[float, tuple[str, str], float]:
    """Accuracy of the accepted values, then the weakest segment and its accuracy."""
    # Step 6: Measure the accepted values, because nobody will look at them again. In production you don't have
    # labels for these, so a person keeps checking the ones audit_sample() picks.
    split = by_segment(accepted)
    weakest = min(split, key=split.get)
    return accuracy(accepted), weakest, split[weakest]


def audit_sample(accepted: list[dict], per_segment: int = 1) -> list[dict]:
    """A stratified random sample: accepted values from every document type and field, not just from the big ones.
    One per segment shows the idea. To measure an error rate, take many more."""
    pick = random.Random(0)  # a fixed seed, so the same run gives the same sample
    strata = [segment(accepted, kind, field) for kind in KINDS for field in SCORED]
    return [r for rows in strata for r in pick.sample(rows, min(per_segment, len(rows)))]


def main() -> None:
    from claude_env import LIVE, get_client
    from demo.checks import check
    from demo.review_replies import replies
    from explain import explained
    from papers.corpus import OVERSIZED, make_corpus
    from review.accuracy import read_values, table

    say = explained({
        1: "One score per field, not per paper: a person then checks one value instead of the whole record.",
        2: "For these papers a person has noted the right answers. Without them, a score is only Claude's opinion.",
        3: "One overall number can hide a field that is often wrong in one type of paper, so the same values are split up.",
        4: "From this score up, labelled values were right often enough. Where no score is safe, a person checks every value.",
        5: "New papers, not used for the thresholds. Each value goes its own way: one doubtful date doesn't hold up the rest.",
        6: "Accepted values skip the review, so measure them: here with labels, in real use with a sample a person checks.",
    })

    per_kind = 5 if LIVE else 10  # papers per document type, in each of the two sets
    papers = [p for i, p in enumerate(make_corpus(100)) if i not in OVERSIZED]
    by_kind = {k: [p for p in papers if p["kind"] == k] for k in KINDS}
    labelled = [p for k in KINDS for p in by_kind[k][:per_kind]]
    new = [p for k in KINDS for p in by_kind[k][per_kind:2 * per_kind]]
    client = get_client(replies(labelled, often=6) + replies(new, often=5))

    say(f"[1] confidence for: {', '.join(SCORED)}")
    rows = read_values(client, labelled)
    say(f"[2] set A: {len(labelled)} labelled papers, {len(rows)} values")
    say(f"[3] overall accuracy: {accuracy(rows):.0%}. Split up:")
    print(table({s: f"{share:.0%}" for s, share in by_segment(rows).items()}))
    limits = set_thresholds(rows)
    say("[4] accept from this confidence up (review = always a person):")
    print(table({s: "review" if limit is None else str(limit) for s, limit in limits.items()}))

    fresh = read_values(client, new)
    accepted, queue = route(fresh, limits)
    say(f"[5] set B: {len(fresh)} new values: {len(accepted)} accepted, {len(queue)} to review")
    for r in queue[:1] + queue[1:][-1:]:
        print(f"      review {r['paper']} {r['field']} = {r['value']} ({r['confidence']})")

    say(f"[6] accepted values right: {f'{measure(accepted)[0]:.0%}' if accepted else 'none were accepted'}")
    say(f"[6] stratified sample a person still checks: {len(audit_sample(accepted))} of {len(accepted)}")
    if simple := [r for r in fresh if r["confidence"] >= 0.80]:
        overall, (kind, field), weakest = measure(simple)
        say(f"[6] with one 0.80 threshold: {overall:.0%}. Its weakest segment,\n"
            f"    {field} in {kind} papers: {weakest:.0%}")

    print("\nReal Claude" if LIVE else "\nScripted replies with planted mistakes: the method is real,\n"
                                       "the numbers are not")
    check("every value was either accepted or sent to review",
          len(accepted) + len(queue) == len(fresh) == len(new) * len(SCORED))
    check("no accepted value is below the threshold of its segment",
          all(r["confidence"] >= limits[r["kind"], r["field"]] for r in accepted))
    unsafe = [s for s, share in by_segment(rows).items() if share < TARGET and limits[s] is None]
    check(f"segments with no safe threshold go to review ({len(unsafe)})",
          not any((r["kind"], r["field"]) in unsafe for r in accepted))
    check(f"every segment with accepted values reaches {TARGET:.0%}",
          bool(accepted) and measure(accepted)[2] >= TARGET)


if __name__ == "__main__":
    main()
