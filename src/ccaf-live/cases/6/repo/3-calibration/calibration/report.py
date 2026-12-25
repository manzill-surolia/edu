"""
96% overall hid 78%: measure and calibrate each claim type.

One average over all claims hides a weak claim type.
  - Measure each type on its own, from a sample checked by people.
  - Repair the weak one with examples, then set its threshold.
  - Only then may a claim of that type go on without a person.

Run:
  python -m calibration.report          scripted replies, no key needed
  python -m calibration.report --live   real Claude (key in .env)
"""

from __future__ import annotations

import sys
from collections import Counter

from calibration.accuracy import Score, by_confidence, score, wrong_fields, wrong_per_field
from calibration.sample import one_sample, stratified
from calibration.thresholds import TARGET, complete, thresholds
from claims.reader import Labelled
from extraction.extract import extract_again
from extraction.prompt import EXAMPLES, system_prompt
from review.routing import AUTOMATIC, DETAILED, ROUTINE, route

OLD_THRESHOLD = 0.90  # the old rule: from here on a claim is automatic, whatever its type

# A name for the type below.
# The claim ids by claim type: {"vehicle": ["VEH-0001", "VEH-0002", ...]}
ClaimsByType = dict[str, list[str]]


#   Good practice: report the model's accuracy for each document type, not only one overall number, because the biggest type decides the average and hides a weak one.

#   Bad practice: trusting one 96% overall score, as overall() reports it: vehicle claims wrong one time in five stay hidden behind the many medical claims.

# overall(): one accuracy for the whole month, each type's accuracy weighted by how many claims it had.
#   def overall(...)          makes a function with this name; main()
#                             runs it
#   month: ClaimsByType       input: last month's automatic claims by type,
#                             {"medical": ["MED-0001", ...], ...}
#   scores: dict[str, Score]  input: each type's Score, measured on
#                             its labelled claims:
#                             {"vehicle": Score(50, 39, 0.94), ...}
#   -> float                  returns the share that was right: 0.96
def overall(month: ClaimsByType, scores: dict[str, Score]) -> float:
    # Step 1:

    # We start an empty list: for each type, how many of its claims were right, as its claims times its accuracy.
    right_per_type = []

    # We go through each claim type in month with its list of ids.
    for kind, ids in month.items():
        # We add the type's number of claims times its accuracy: 350 * 0.78 = 273.0 for "vehicle".
        right_per_type.append(len(ids) * scores[kind].accuracy)

    # We add them up with sum(): the claims of the month that were right.
    right_in_month = sum(right_per_type)

    # We start an empty list for the number of claims of each type.
    claims_per_type = []

    # We go through the lists of ids in month, one per type.
    for ids in month.values():
        # We add the number of ids in the list, len(ids): 350 for "vehicle".
        claims_per_type.append(len(ids))

    # We add them up with sum(): all the month's claims, 5,000.
    claims_in_month = sum(claims_per_type)

    # We return the claims that were right divided by all the claims: the one accuracy for the whole month.
    return right_in_month / claims_in_month



def shown(value) -> str:
    return "null" if value is None else f"{value:,}" if isinstance(value, (int, float)) else str(value)


def shown_limit(limit: float | None) -> str:
    return "none" if limit is None else f"{limit:.2f}"


def mistakes(claims: list[Labelled]) -> list[str]:
    """One line per field that goes wrong: how often, and the first wrong value next to what a person read."""
    first = {}
    for claim in claims:
        for name in wrong_fields(claim):
            first.setdefault(name, f"{shown(claim.record.get(name))} -> {shown(claim.truth[name])}")
    return [f"{name:<14}{count:>5}  {first[name]}" for name, count in sorted(wrong_per_field(claims).items())]


def routed(labelled: dict[str, list[Labelled]], limits: dict[str, float | None]) -> dict[str, tuple[str, str]]:
    """{claim id: (where it goes, why)} for all labelled claims."""
    return {claim.claim_id: route(kind, claim.record, limits) for kind, claims in labelled.items() for claim in claims}


def counted(labelled: dict[str, list[Labelled]], ways: dict[str, tuple[str, str]]) -> Counter:
    """How many claims take each way, and how many of the automatic ones are wrong."""
    count = Counter(way for way, _ in ways.values())
    for claim in (claim for claims in labelled.values() for claim in claims):
        count["wrong"] += ways[claim.claim_id][0] == AUTOMATIC and bool(wrong_fields(claim))
    return count


def main() -> None:
    from claims.month import automated
    from claims.reader import read_labelled, read_vehicle_texts
    from claude_env import LIVE, get_client
    from demo.scripted_claude import scripted_claude
    from explain import explained

    say = explained({
        1: "An average over all claims. Most of them are medical, so it says little about the two small types.",
        2: "A fixed number from every type. One sample of the whole month holds too few vehicle claims.",
        3: "People read these claims again. For each type: how many are right, and how sure did Claude say it was?",
        4: "Which field goes wrong, and how? That tells us what the examples have to show.",
        5: "A threshold helps only if claims with a higher confidence are right more often. Labelled claims show it.",
        6: "Each example shows one kind of claim, with the reason. None is a labelled claim: Claude would see its answer.",
        7: "All labelled vehicle claims are extracted again. An example can also break a claim that was right.",
        8: "A null, or a field under the threshold of its claim type, goes to a person. The rest goes on alone.",
    })
    month = automated()
    sample = stratified(month)
    labelled = read_labelled(sample)
    scores = {kind: score(claims) for kind, claims in labelled.items()}

    print(f"BEFORE: automatic from {OLD_THRESHOLD:.2f}, for every claim type")
    say(f"[1] {sum(map(len, month.values())):,} automatic claims last month: {overall(month, scores):.0%} right")
    mixed = one_sample(month, sum(map(len, sample.values())))
    say(f"[2] {'to check':<12}{'month':>7}{'one sample':>13}{'per type':>11}")
    for kind, ids in month.items():
        print(f"    {kind:<12}{len(ids):>7,}{mixed[kind]:>13}{len(sample[kind]):>11}")
    say(f"[3] {'type':<12}{'right':>7}{'':>6}{'stated':>9}{'gap':>12}")
    for kind, s in scores.items():
        print(f"    {kind:<12}{f'{s.right}/{s.claims}':>7}{s.accuracy:>6.0%}{s.stated:>9.0%}{s.gap:>5} point{'s' * (s.gap != 1)}")

    vehicle = labelled["vehicle"]
    say(f"[4] {'vehicle field':<14}{'wrong':>5}  for example: kept -> right")
    for line in mistakes(vehicle):
        print(f"    {line}")
    say(f"[5] vehicle, by stated confidence (goal: {TARGET:.0%} right)")
    for (low, high), s in by_confidence(vehicle).items():
        print(f"    {low:.2f} to {high:.2f}   {f'{s.right}/{s.claims}':>5} right  {s.accuracy:>4.0%}")
    before = thresholds(labelled)
    print(f"    threshold: {', '.join(f'{kind} {shown_limit(limit)}' for kind, limit in before.items())}")

    print("\nAFTER: examples, then a threshold for each claim type")
    examples = [] if "--no-examples" in sys.argv else EXAMPLES
    say(f"[6] examples in the prompt: {len(examples)}")
    for example in examples:
        print(f"    - {example['shows']}")
    client = get_client([scripted_claude] * len(vehicle))
    if LIVE:
        print(f"    ({len(vehicle)} calls now, one per claim: this takes some minutes)")
    again = labelled | {"vehicle": extract_again(client, vehicle, read_vehicle_texts(), system_prompt(examples))}
    all_, given = score(again["vehicle"]), score([claim for claim in again["vehicle"] if complete(claim)])
    say(f"[7] vehicle again: {all_.right}/{all_.claims} right, {all_.accuracy:.0%}")
    print(f"    without a null: {given.right}/{given.claims} right, {given.accuracy:.0%}; stated {given.stated:.0%}")
    limits = thresholds(again)
    say(f"[5] vehicle threshold, worked out again: {shown_limit(limits['vehicle'])}")

    old = counted(labelled, routed(labelled, dict.fromkeys(labelled, OLD_THRESHOLD)))
    ways = routed(again, limits)
    new = counted(again, ways)
    say(f"[8] {sum(map(len, again.values()))} labelled claims{'before':>12}{'after':>8}")
    for name, key in ((AUTOMATIC, AUTOMATIC), ("  wrong ones", "wrong"), (ROUTINE, ROUTINE), (DETAILED, DETAILED)):
        print(f"    {name:<19}{old[key]:>12}{new[key]:>8}")
    for wanted in (ROUTINE, DETAILED):  # one vehicle claim of each review, as an example
        examples_of = [f"{c.claim_id} {wanted.split()[0]}: {ways[c.claim_id][1]}" for c in again["vehicle"] if ways[c.claim_id][0] == wanted]
        print("".join(f"    {line}\n" for line in examples_of[:1]), end="")

    print("\nThe thresholds were set on these same claims. The next\nsample of automatic claims is the real test.")
    if not LIVE:
        print("The new answers are scripted. Add --live to see what\nClaude does.")


if __name__ == "__main__":
    main()
