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

# ValueRows: a list of value rows, one dict per value read from a paper.
ValueRows = list[dict]

# AcceptedAndQueue: two lists of rows, the accepted values, then the queue.
AcceptedAndQueue = tuple[ValueRows, ValueRows]

# Segment: one document type and one field, ("narrative", "sample_size").
Segment = tuple[str, str]

# Measurement: the overall accuracy, the weakest segment, its accuracy.
Measurement = tuple[float, Segment, float]


#   Good practice: set a separate confidence threshold for each document type and field from labelled data, and always send a segment where no score is safe to a person.

#   Bad practice: one threshold for everything: where the model is wrong with high confidence, its wrong values pass without review.

# threshold(): the lowest confidence from which one segment's accepted values are right often enough, or None if there is none.
#   def threshold(...)  makes a function with this name; set_thresholds()
#                       calls it once for each segment
#   rows: list[dict]    input: one segment's labelled values, such as the
#                       sample_size values of the narrative papers
#   -> float | None     returns the threshold, such as 0.9, or None
def threshold(rows: list[dict]) -> float | None:
    # Step 4:

    # We try each confidence that occurs in the rows as a limit, from the lowest up.
    #   {r["confidence"] for r in rows}  a set: each score in the rows once
    #   sorted(...)                      the scores in a list, lowest first
    for limit in sorted({r["confidence"] for r in rows}):
        # We start an empty list for the values a person would skip at this limit.
        accepted = []

        # We go through the segment's values one by one.
        for r in rows:
            # If the value is scored at or above the limit, we append it to accepted: nobody would check it.
            if r["confidence"] >= limit:
                accepted.append(r)

        # The first limit with at least MIN_LABELS accepted values, TARGET (95%) of them right by accuracy(accepted), is the threshold.
        if len(accepted) >= MIN_LABELS and accuracy(accepted) >= TARGET:
            return limit

    # None: no limit leaves MIN_LABELS values that are right often enough, so a person checks every value of this segment.
    return None


def set_thresholds(rows: list[dict]) -> dict[tuple[str, str], float | None]:
    return {(kind, field): threshold(segment(rows, kind, field)) for kind in KINDS for field in SCORED}


# route(): splits the new values into the ones accepted and the ones a person checks, by each segment's threshold.
#   def route(...)       makes a function with this name; main() calls it
#   rows: list[dict]     input: the new values, one row each, such as the
#                        sample_size of a narrative paper, scored 0.9
#   limits: dict         input: each (kind, field) -> its threshold, from
#                        set_thresholds(); None where no score is safe
#   -> AcceptedAndQueue  returns two lists: accepted, then the queue
def route(rows: list[dict], limits: dict) -> AcceptedAndQueue:
    # We start an empty list for the values accepted without review.
    accepted = []

    # We start an empty list, queue, for the values a person checks.
    queue = []

    #   Good practice: route review value by value, not record by record: a value below its segment's threshold goes to a person, and the others are accepted.

    #   Bad practice: accepting any value scored high, even where the labels showed no safe threshold: a confidently wrong sample size goes in unchecked.

    # Step 5:

    # We go through the values one by one.
    for r in rows:
        # We look up the threshold that set_thresholds() found for this value's segment, its (kind, field), or None.
        limit = limits[r["kind"], r["field"]]

        # If the segment has a threshold and the value is scored at or above it, we append the value to accepted.
        if limit is not None and r["confidence"] >= limit:
            accepted.append(r)
        else:
            # If not, the value joins the queue: where no score is safe (None), a person checks every value.
            queue.append(r)

    # We return both lists.
    return accepted, queue


#   Good practice: keep a person checking a sample of the values you accept without review, from every segment, so errors the model makes with high confidence still show.

#   Bad practice: cutting human review because the overall accuracy looks high: 97% right overall can hide a segment that is only 50% right.

# measure(): how right the accepted values are, overall and in their weakest segment.
#   def measure(...)      makes a function with this name; main() calls it
#   accepted: list[dict]  input: the values accepted without review, such
#                         as the funder of one table paper, scored 0.95
#   -> Measurement        returns three: the overall accuracy, the
#                         weakest segment and that segment's accuracy
def measure(accepted: list[dict]) -> Measurement:
    # Step 6:

    # by_segment(accepted) gives the accuracy of each document type and field among the accepted values.
    split = by_segment(accepted)

    # The weakest segment is the one with the lowest accuracy: min() picks it.
    #   min(split, ...)  the segment with the smallest value
    #   key=split.get    compares segments by their accuracy in split
    weakest = min(split, key=split.get)

    # We return three values at once: the overall accuracy, then the weakest segment and its own accuracy.
    #   accuracy(accepted)  the share of all accepted values that is right
    #   weakest             the segment: ("narrative", "sample_size")
    #   split[weakest]      the share right in that segment alone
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
