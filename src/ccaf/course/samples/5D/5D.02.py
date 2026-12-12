"""5D.02 · Calibrating with a Validation Set

Problem: A stated confidence of 0.9 is only a claim until you check it. The naive
rule "accept when the model says 90%" lets through due dates, where the model is
overconfident, well below the 97% accuracy target, and keeps most invoice totals,
where it is underconfident, away from auto-accept.

Solution: Score a labelled validation set, bin it by stated confidence and compare
each bin's real accuracy: the reliability diagram and the expected calibration
error (ECE) show where the scores are wrong. Each field's routing threshold is
then picked from real accuracy on one half of the set and checked on the other
half. A field with no safe threshold sends every value to review.

Flow:
  Validate:  labelled set -> split in halves -> bin by confidence -> accuracy vs claim, ECE
  Threshold: walk the cut-off down -> 30+ items, still 97% right? ↺
  Check:     held-out half -> naive 0.90 vs calibrated

Run: python 5D.02.py (offline, standard library only).
"""

# Standard library only: random builds a repeatable synthetic set; dataclass holds
# one labelled item.
import random
from dataclasses import dataclass

# The routing goal, and the uncalibrated rule it is compared with.
TARGET_ACCURACY = 0.97  # auto-accepted values must be at least this accurate
MIN_SUPPORT = 30  # a threshold backed by fewer accepted items is noise
NAIVE_THRESHOLD = 0.90  # "accept when the model says 90%": the uncalibrated rule


# One labelled extraction: the field, what the model claimed, and what was true.
@dataclass(frozen=True)
class Item:
    field: str  # which invoice field this is
    confidence: float  # what the model said
    correct: bool  # what a reviewer found when checking against ground truth


# Step 1: builds the labelled validation set.
def labelled_set(seed: int = 7, per_field: int = 1500) -> list[Item]:
    """Synthetic stand-in for a hand-labelled sample of production extractions."""
    rng = random.Random(seed)
    # How often each field is really right at a stated confidence c. The total is
    # underconfident (it is printed on the page); the due date is overconfident,
    # because dates are often inferred from payment terms.
    truth = {"invoice_total": lambda c: min(1.0, c + 0.1),
             "due_date": lambda c: c - 0.08}
    # per_field items for each field, with confidences from 0.4 to 1.0; each one is
    # correct with that field's true accuracy at its confidence.
    return [Item(field, c, rng.random() < truth[field](c))
            for field in truth
            for c in (round(rng.uniform(0.4, 1.0), 3) for _ in range(per_field))]


# The share of items that were right.
def accuracy(items: list[Item]) -> float:
    return sum(i.correct for i in items) / len(items)


# Step 3: bins the items by stated confidence, each bin 0.1 wide.
def reliability(items: list[Item]) -> list[tuple[float, int, float, float]]:
    """RELIABILITY DIAGRAM data: (bin start, count, mean confidence, accuracy)."""
    rows = []
    for start in (b / 10 for b in range(10)):  # bins 0.0-0.1 up to 0.9-1.0
        inside = [i for i in items if start <= i.confidence < start + 0.1]
        # Each non-empty bin: what the model claimed on average vs how often it was right.
        if inside:
            mean_conf = sum(i.confidence for i in inside) / len(inside)
            rows.append((start, len(inside), mean_conf, accuracy(inside)))  # one row
    return rows


# Step 4: one number for the whole set; bigger bins weigh more.
def ece(items: list[Item]) -> float:
    """EXPECTED CALIBRATION ERROR: the count-weighted gap between claim and truth."""
    return sum(n / len(items) * abs(acc - conf)
               for _, n, conf, acc in reliability(items))


# Step 4: prints the reliability diagram as text bars, flags miscalibrated bins and
# prints the ECE.
def draw(field: str, items: list[Item]) -> None:
    print(f"\n{field}  (# = real accuracy, | = stated confidence)")
    for start, n, conf, acc in reliability(items):
        # A 41-character bar: # up to the real accuracy, | at the stated confidence.
        bar = list("#" * round(acc * 40) + " " * (41 - round(acc * 40)))
        bar[round(conf * 40)] = "|"
        gap = acc - conf  # below zero: the model claimed more than it delivered
        # MISCALIBRATION: a bin that is big enough and off by more than 5 points.
        flag = "" if n < 20 or abs(gap) <= 0.05 else (  # small or close: no flag
            "OVERCONFIDENT" if gap < 0 else "underconfident")
        print(f"  {start:.1f}-{start + 0.1:.1f} n={n:3d} {''.join(bar)} "
              f"acc {acc:.2f} vs {conf:.2f} {flag}")
    # The summary number: 0 would mean perfectly calibrated.
    print(f"  ECE = {ece(items):.3f}")


# Steps 5-6: picks a field's threshold from real accuracy, not from what the model claims.
def pick_threshold(items: list[Item]) -> float | None:
    """The lowest cut-off that meets the target, and keeps meeting it at every higher
    cut-off. One lucky pass at a low cut-off is noise, not a threshold."""
    best = None
    for t in (x / 100 for x in range(99, 49, -1)):  # Step 5: walk down from the top ↺
        accepted = [i for i in items if i.confidence >= t]
        # Step 6: too few accepted items to judge, so try a lower cut-off.
        if len(accepted) < MIN_SUPPORT:
            continue
        # The first cut-off that misses the target ends the walk.
        if accuracy(accepted) < TARGET_ACCURACY:
            break
        best = t  # still on target: the lowest safe cut-off so far
    return best  # None: no safe threshold, so every value of this field is reviewed


# Step 8: checks one threshold on held-out items: the share it auto-accepts, and
# how accurate those are.
def report(label: str, items: list[Item], t: float | None) -> None:
    if t is None:  # no safe threshold was found
        print(f"  {label:<11} none: every value goes to review")
        return
    # The items this threshold would auto-accept, and whether they meet the target.
    accepted = [i for i in items if i.confidence >= t]
    ok = "meets" if accuracy(accepted) >= TARGET_ACCURACY else "MISSES"  # the verdict
    print(f"  {label:<11} t={t:.2f} auto-accepts {len(accepted) / len(items):4.0%} "
          f"at accuracy {accuracy(accepted):.3f} ({ok} {TARGET_ACCURACY})")


# Calibrate each field on one half of the set, then check the thresholds on the other.
if __name__ == "__main__":
    data = labelled_set()  # Step 1: the labelled validation set
    random.Random(1).shuffle(data)
    calib, test = data[::2], data[1::2]  # Step 2 - HOLD-OUT: fit on one half, check the other
    for field in ("invoice_total", "due_date"):
        fit = [i for i in calib if i.field == field]  # this field's items in each half
        held = [i for i in test if i.field == field]
        draw(field, fit)  # Steps 3-4: reliability diagram and ECE on the fit half
        # Step 7: both thresholds are judged on items they were not picked from.
        print(f"  thresholds, checked on the {len(held)} held-out items:")
        report("naive", held, NAIVE_THRESHOLD)
        report("calibrated", held, pick_threshold(fit))  # Steps 5-6 pick this one
