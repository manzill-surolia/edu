"""5D.03 · Stratified Sampling — Why Random Misses What Matters

Problem: Reviewers have eight hours a day. A random sample spends them mostly on
confident, common, low-stakes outputs, which are rarely wrong, so few errors are
found, rare and high-stakes outputs are barely seen, and most reviews are wasted.

Solution: A stratified sample splits the outputs into strata (confidence band ×
rare category × stakes) and weights the review budget toward the risky ones, while
every stratum still gets a few reviews. Inverse-probability weights keep the
error-rate estimate unbiased. Both samplers run for 200 simulated days on the
same outputs.

Flow:
  Strata:   band × rare × stakes -> weight each stratum
  Allocate: floor for every stratum -> rest by size × weight -> hand out the leftovers
  Sample:   draw within each stratum -> weight = outputs it stands for
  Compare:  random vs stratified, 200 days -> errors found, unbiased estimate

Run: python 5D.03.py (offline, standard library only).
"""

# Standard library only: random simulates outputs and draws samples, defaultdict
# groups outputs into strata, dataclass holds one output.
import random
from collections import defaultdict
from dataclasses import dataclass

# The review budget: eight reviewer-hours at four minutes per review.
HOURS, MINUTES_PER_REVIEW = 8, 4
BUDGET = HOURS * 60 // MINUTES_PER_REVIEW  # 120 reviews a day
# The mix of document types; customs forms are the rare category.
CATEGORIES = {"invoice": 0.70, "receipt": 0.25, "customs_form": 0.05}
RARE = {"customs_form"}
# STRATUM WEIGHTS: how much more review attention a stratum gets per output.
WEIGHT = {"band": {"low": 6, "mid": 2, "high": 1}, "rare": 3, "high_stakes": 3}
FLOOR = 2  # COVERAGE: every stratum gets reviews, so drift in "safe" ones shows up


# One model output. The simulation knows whether it is wrong; in real life only a
# review finds out.
@dataclass(frozen=True)
class Output:
    confidence: float  # what the model said
    category: str  # invoice, receipt or customs_form
    amount: float  # the money at stake
    wrong: bool  # ground truth, known only after a review

    # Step 1: the output's stratum: confidence band × rare category × high stakes.
    @property
    def stratum(self) -> tuple[str, bool, bool]:
        band = "low" if self.confidence < 0.7 else "mid" if self.confidence < 0.9 \
            else "high"  # the confidence band
        return band, self.category in RARE, self.amount >= 10_000


# Simulates a day's outputs. Lower confidence and rare categories mean more errors,
# which is what makes some strata worth more review than others.
def population(rng: random.Random, n: int = 5000) -> list[Output]:
    outputs = []
    for _ in range(n):  # one simulated output per pass
        category = rng.choices(list(CATEGORIES), weights=CATEGORIES.values())[0]
        confidence = rng.betavariate(6, 1.5)  # mostly confident: mean 0.8
        amount = rng.lognormvariate(7, 1.4)  # mostly small, with a long tail of big ones
        p_wrong = 0.01 + 0.8 * (1 - confidence) ** 2  # less sure, more often wrong
        p_wrong *= 3 if category in RARE else 1  # rare inputs are harder
        outputs.append(Output(confidence, category, amount, rng.random() < p_wrong))
    return outputs


# The baseline: BUDGET outputs drawn uniformly at random.
def random_sample(outputs, rng) -> list[tuple[Output, float]]:
    """Each review stands for len/BUDGET outputs (its inverse-probability weight)."""
    return [(o, len(outputs) / BUDGET) for o in rng.sample(outputs, BUDGET)]


# The stratified sampler: the same budget, spent where the errors and stakes are.
def stratified_sample(outputs, rng) -> list[tuple[Output, float]]:
    strata = defaultdict(list)  # stratum -> its outputs
    for o in outputs:
        strata[o.stratum].append(o)

    # Step 2: a stratum's weight multiplies its three factors.
    def weight(key):
        band, rare, high_stakes = key  # the stratum's three parts
        return (WEIGHT["band"][band] * (WEIGHT["rare"] if rare else 1)
                * (WEIGHT["high_stakes"] if high_stakes else 1))

    # ALLOCATION: a floor for every stratum, the rest in proportion to size × weight.
    spare = BUDGET - FLOOR * len(strata)  # Step 3: the floors come off the top
    total = sum(len(members) * weight(k) for k, members in strata.items())
    share = {k: spare * len(m) * weight(k) / total for k, m in strata.items()}  # Step 4
    alloc = {k: FLOOR + int(s) for k, s in share.items()}  # floor + whole reviews
    # Step 5 - Largest remainder: hand out the reviews that rounding down left over.
    for k in sorted(share, key=lambda k: share[k] % 1, reverse=True)[
            :BUDGET - sum(alloc.values())]:
        alloc[k] += 1  # one more review for this stratum
    # Steps 6-7: draw each stratum's reviews; each one stands for len(members) / k outputs.
    picked = []
    for key, members in strata.items():
        k = min(len(members), alloc[key])  # a tiny stratum is reviewed in full
        picked += [(o, len(members) / k) for o in rng.sample(members, k)]
    return picked


# Scores one day's sample: errors found, how useful the reviews were, and the
# estimated error rate for all n outputs.
def score(sample: list[tuple[Output, float]], n: int) -> dict:
    found = [o for o, _ in sample if o.wrong]  # the errors this sample caught
    return {
        "reviews": len(sample),  # the reviews actually done
        "errors": len(found),
        "per_hour": len(found) / HOURS,
        "hit_rate": len(found) / len(sample),  # BURNOUT: share of reviews that matter
        "high_stakes": sum(o.amount >= 10_000 for o in found),  # costly errors caught
        "rare": sum(o.category in RARE for o in found),  # rare-category errors caught
        # Step 9 - UNBIASED ESTIMATE: weight each review by how many outputs it stands for.
        "est_rate": sum(w for o, w in sample if o.wrong) / n,
    }


# Run both samplers on the same outputs for 200 days and compare the averages.
if __name__ == "__main__":
    rng = random.Random(42)  # fixed seed: the same result on every run
    outputs = population(rng)
    true_rate = sum(o.wrong for o in outputs) / len(outputs)  # known only in a simulation
    print(f"{len(outputs)} outputs, {true_rate:.1%} wrong; budget {HOURS} reviewer-"
          f"hours = {BUDGET} reviews")
    # The table header: one row per sampler follows, averaged over the days.
    print(f"\n{'':<11}{'reviews':>8}{'errors':>7}{'per hour':>9}{'hit rate':>9}"
          f"{'high-stakes':>12}{'rare':>5}{'est. rate':>10}")
    for name, sampler in (("random", random_sample), ("stratified", stratified_sample)):
        # Step 8: 200 days of review, so the comparison is not one lucky draw.
        days = [score(sampler(outputs, rng), len(outputs)) for _ in range(200)]
        avg = {k: sum(d[k] for d in days) / len(days) for k in days[0]}  # mean per column
        print(f"{name:<11}{avg['reviews']:>8.0f}{avg['errors']:>7.1f}"
              f"{avg['per_hour']:>9.1f}{avg['hit_rate']:>9.0%}"
              f"{avg['high_stakes']:>12.1f}{avg['rare']:>5.1f}{avg['est_rate']:>10.1%}")
    # Step 9: both estimates land near the true rate, thanks to the weights.
    print(f"\nBoth estimates centre on the true rate ({true_rate:.1%}): each review is "
          "weighted by the number of outputs it stands for.")
