"""
Decides per field whether a value is accepted or a person checks it.

  - Labelled papers set a confidence threshold per type and field.
  - New papers are routed value by value against those thresholds.
  - The accepted values are measured, since nobody looks at them again.

Run:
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
    # Step 4: Calibrate review thresholds using labeled validation sets: one confidence threshold per segment.
    #
    #   A threshold is the score from which a value is trusted without a person: too low, and wrong values slip through; too high, and people check values that were right. The labelled rows show where it lies. In the scripted run, values scored 0.95 or more were right often enough in most segments, but no score makes sample_size in narrative papers safe, because Claude was wrong there with high confidence.
    #
    #   Good practice: set a separate confidence threshold for each document type and field from labelled data, and always send a segment where no score is safe to a person.
    #   Bad practice: one threshold for everything: where Claude is wrong with high confidence, its wrong values pass without review.
    #
    #   So each score of the segment is tried from the lowest up, and the first at which enough accepted values reach TARGET is the threshold, or None: threshold(rows) finds it, and set_thresholds(rows) runs it for every segment.
    # Every score that occurs in this segment, from the lowest up, is tried as the limit.
    for limit in sorted({r["confidence"] for r in rows}):
        # The values a person would skip at this limit: those scored at or above it.
        accepted = [r for r in rows if r["confidence"] >= limit]
        # The first limit with at least MIN_LABELS accepted values, TARGET (95%) of them right, is the threshold.
        if len(accepted) >= MIN_LABELS and accuracy(accepted) >= TARGET:
            return limit
    # None: no score separates right from wrong here, so a person checks every value of this segment.
    return None


def set_thresholds(rows: list[dict]) -> dict[tuple[str, str], float | None]:
    return {(kind, field): threshold(segment(rows, kind, field)) for kind in KINDS for field in SCORED}


def route(rows: list[dict], limits: dict) -> tuple[list[dict], list[dict]]:
    """The accepted values, and the ones a person checks."""
    accepted, queue = [], []
    # Step 5: Route low-confidence extractions to human review, value by value, by each segment's threshold.
    #
    #   Each value of a new paper goes its own way, so one doubtful date does not hold up the rest of the record. In the scripted run paper-082's month comes back scored 0.55, below its segment's 0.95, so a person checks that one value while its other fields go on; and sample_size in narrative papers has no threshold, so it goes to a person even at 0.98 (paper-041).
    #
    #   Good practice: route review value by value, not record by record: a value below its segment's threshold goes to a person, and the others are accepted.
    #   Bad practice: accepting any value scored high, even where the labels showed no safe threshold: a confidently wrong sample size goes in unchecked.
    #
    #   So every value of set B, papers that played no part in setting the thresholds, goes to accepted or to the queue for a person: route(rows, limits) does it.
    for r in rows:
        # limits[kind, field] is the threshold set_thresholds(rows) found for this value's segment, or None.
        limit = limits[r["kind"], r["field"]]
        # Accepted only with a threshold and a confidence at or above it; everything else joins the queue for a person.
        (accepted if limit is not None and r["confidence"] >= limit else queue).append(r)
    return accepted, queue


def measure(accepted: list[dict]) -> tuple[float, tuple[str, str], float]:
    """Accuracy of the accepted values, then the weakest segment and its accuracy."""
    # Step 6: Measure error rates in high-confidence extractions, segment by segment, before reducing human review.
    #
    #   Accepted values skip the person, so nobody will look at them again: if they are often wrong, nothing shows it. Set B has labels, so here they can be measured; in real use a person checks a few accepted values from every segment, picked by audit_sample(accepted, per_segment). In the scripted run one 0.80 threshold for everything would look fine at 97% overall, while sample_size in narrative papers would be only 50% right.
    #
    #   Good practice: keep a person checking a sample of the values you accept without review, from every segment, so errors Claude makes with high confidence still show.
    #   Bad practice: cutting human review because the overall accuracy looks high: 97% right overall can hide a segment that is only 50% right.
    #
    #   So the accepted values are scored overall and per segment, and the weakest segment, the one with most errors, is named: measure(accepted) does it.
    # by_segment(rows) gives the accuracy of every document type and field among the accepted values.
    split = by_segment(accepted)
    # The weakest segment is the one with the lowest accuracy: the first place to look before trusting the thresholds.
    weakest = min(split, key=split.get)
    # The overall accuracy, then the weakest segment and its own accuracy.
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
