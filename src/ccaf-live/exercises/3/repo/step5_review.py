"""
E3.5 · Confidence per field, checked against labels, then used for routing
Exercise 3 · Build a Structured Data Extraction Pipeline

WHAT THE EXAM TESTS
  - Ask for a confidence score per field, not one per document: a person then checks one value, not the whole paper.
  - A score is only the model's opinion until you compare it with labelled papers. Set thresholds from that.
  - Break accuracy down by document type AND field. A good overall number can hide one segment that is often wrong.

EXAM TRAP
  One global threshold such as 0.80 because "overall accuracy is over 90%". Where the model is confidently wrong,
  wrong values pass straight through. Such a segment needs a higher threshold, or a person every time.

RUN
  python step5_review.py          scripted replies for 80 papers, no key needed
  python step5_review.py --live   real Claude reads 40 papers: 40 calls
"""

from __future__ import annotations

from claude_env import LIVE, get_client, reply, tool_use
from corpus import KINDS, OVERSIZED, make_corpus
from step1_extract import FIELDS, SCHEMA, SYSTEM, TOOL, ask, check, extract

SCORED = ("study_type", "published", "sample_size", "funder")
PER_KIND = 5 if LIVE else 10   # labelled papers per document type, in each of the two sets
TARGET = 0.95                  # accuracy that accepted values must reach
MIN_LABELS = 5                 # fewer accepted labels than this prove nothing. Use far more for real decisions

# Step 1: One number per field, inside the same tool call. A strict schema can't limit it to 0-1 (minimum is not
# supported), so the description says it. A null needs a score as well: "not stated" can be wrong too.
CONFIDENCE = {"type": "object", "additionalProperties": False, "required": list(SCORED),
              "description": "For each field, 0 to 1: how sure you are that the value, or null, is what the document says.",
              "properties": {f: {"type": "number"} for f in SCORED}}
SCORED_TOOL = {**TOOL, "input_schema": {**SCHEMA, "properties": {**FIELDS, "confidence": CONFIDENCE},
                                        "required": [*FIELDS, "confidence"]}}


def same(value, label) -> bool:
    """Text matches without caring about capitals or a leading "the"."""
    return str(value).casefold().removeprefix("the ") == str(label).casefold()


def read_values(client, papers: list[dict]) -> list[dict]:
    """One row per field: the value, its confidence, and whether it matches the label."""
    # Step 2: Run the papers a person has already labelled. Without labels there is no accuracy to compare with.
    rows = []
    for paper in papers:
        found = extract(client, ask(paper["text"]), system=SYSTEM, tool=SCORED_TOOL)
        for field in SCORED:
            value, score = (found[field], found["confidence"][field]) if found else (None, 0.0)
            rows.append({"paper": paper["id"], "kind": paper["kind"], "field": field, "value": value,
                         "confidence": score, "right": found is not None and same(value, paper["gold"][field])})
    return rows


def accuracy(rows: list[dict]) -> float:
    """Share of rows that are right. An empty list has nothing wrong in it, so it counts as 100%."""
    return sum(r["right"] for r in rows) / len(rows) if rows else 1.0


def segment(rows: list[dict], kind: str, field: str) -> list[dict]:
    return [r for r in rows if r["kind"] == kind and r["field"] == field]


def threshold(rows: list[dict]) -> float | None:
    # Step 4: The lowest score at which the accepted labels reach the target. None means that no score separates
    # right from wrong here, so a person checks every value of this segment.
    for limit in sorted({r["confidence"] for r in rows}):
        accepted = [r for r in rows if r["confidence"] >= limit]
        if len(accepted) >= MIN_LABELS and accuracy(accepted) >= TARGET:
            return limit
    return None


def show_table(cell) -> None:
    """Document types down, fields across. cell(kind, field) gives the text."""
    print(" " * 14 + "".join(f"{f:>{len(f) + 1}}" for f in SCORED))
    for kind in KINDS:
        print(f"  {kind:12}" + "".join(f"{cell(kind, f):>{len(f) + 1}}" for f in SCORED))


def scripted(papers: list[dict], often: int) -> list:
    """Scripted Claude with two planted weak spots: narrative papers often get the number of people who signed up,
    with HIGH confidence, and some table papers get the wrong month, with LOW confidence."""
    replies = []
    for paper in papers:
        i = int(paper["id"][-3:])
        nth = i // 4 % 10  # position among the ten papers of this type
        found = dict(paper["gold"])
        sure = {f: round(0.99 - (i % 5) / 100, 2) for f in SCORED}
        if paper["kind"] == "narrative" and nth < often:
            found["sample_size"] += 5 + (i * 7) % 30  # the people who left, counted in
        if paper["kind"] == "table" and nth < 2:
            year, month = found["published"].split("-")
            found["published"], sure["published"] = f"{year}-{int(month) % 12 + 1:02d}", 0.55
        replies.append(reply("tool_use", tool_use(f"t{i}", "record_study", {**found, "confidence": sure})))
    return replies


def main() -> None:
    papers = [p for i, p in enumerate(make_corpus(100)) if i not in OVERSIZED]
    by_kind = {k: [p for p in papers if p["kind"] == k] for k in KINDS}
    labelled = [p for k in KINDS for p in by_kind[k][:PER_KIND]]
    new = [p for k in KINDS for p in by_kind[k][PER_KIND:2 * PER_KIND]]
    client = get_client(scripted(labelled, often=6) + scripted(new, often=5))

    print(f"[1] confidence for: {', '.join(SCORED)}")
    rows = read_values(client, labelled)
    print(f"[2] set A: {len(labelled)} labelled papers, {len(rows)} values")

    # Step 3: The overall number first, then the same rows split by document type and field.
    print(f"[3] overall accuracy: {accuracy(rows):.0%}. Split up:")
    show_table(lambda kind, field: f"{accuracy(segment(rows, kind, field)):.0%}")

    limits = {(k, f): threshold(segment(rows, k, f)) for k in KINDS for f in SCORED}
    print("[4] accept from this confidence up (review = always a person):")
    show_table(lambda kind, field: "review" if limits[kind, field] is None else str(limits[kind, field]))

    # Step 5: Route papers that played no part in setting the thresholds. Each value goes its own way, so one
    # doubtful date does not hold up the rest of the record.
    fresh, accepted, queue = read_values(client, new), [], []
    for r in fresh:
        limit = limits[r["kind"], r["field"]]
        (accepted if limit is not None and r["confidence"] >= limit else queue).append(r)
    print(f"[5] set B: {len(fresh)} new values: {len(accepted)} accepted, {len(queue)} to review")
    for r in queue[:1] + queue[1:][-1:]:
        print(f"      review {r['paper']} {r['field']} = {r['value']} ({r['confidence']})")

    # Step 6: Measure the accepted values, because nobody will look at them again. In production you don't have
    # labels for these, so keep checking a random sample from every segment, high confidence included.
    simple = [r for r in fresh if r["confidence"] >= 0.80]
    print(f"[6] accepted values right: {f'{accuracy(accepted):.0%}' if accepted else 'none were accepted'}")
    if simple:
        weak = min(((k, f) for k in KINDS for f in SCORED), key=lambda s: accuracy(segment(simple, *s)))
        print(f"[6] with one 0.80 threshold: {accuracy(simple):.0%}. Its weakest segment,\n"
              f"    {weak[1]} in {weak[0]} papers: {accuracy(segment(simple, *weak)):.0%}")

    print("\nReal Claude" if LIVE else "\nScripted replies with planted mistakes: the method is real,\nthe numbers are not")
    check("every value was either accepted or sent to review", len(accepted) + len(queue) == len(fresh) == len(new) * len(SCORED))
    check("no accepted value is below the threshold of its segment",
          all(r["confidence"] >= limits[r["kind"], r["field"]] for r in accepted))
    below = [s for s in limits if accuracy(segment(rows, *s)) < TARGET and limits[s] is None]
    check(f"segments with no safe threshold go to review ({len(below)})", not any((r["kind"], r["field"]) in below for r in accepted))
    check(f"every segment with accepted values reaches {TARGET:.0%}",
          bool(accepted) and all(accuracy(segment(accepted, k, f)) >= TARGET for k in KINDS for f in SCORED))


if __name__ == "__main__":
    main()
