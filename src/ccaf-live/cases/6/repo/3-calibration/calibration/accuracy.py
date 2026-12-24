"""
Right or wrong, field by field, and how sure Claude said it was.

A claim is right only when all of its fields are right.
  - So its confidence is that of its weakest field, not the average.
  - Three sure fields must not hide a doubtful amount.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

from claims.reader import Labelled


def is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def same(kept, truth) -> bool:
    """Is one recorded value right? Amounts to the cent; for words, capital letters and hyphens don't matter."""
    if kept is None or truth is None:
        return kept is truth  # null is right when the document doesn't give the value, and only then
    if is_number(kept) and is_number(truth):
        return round(kept, 2) == round(truth, 2)
    return isinstance(kept, str) and isinstance(truth, str) and plain(kept) == plain(truth)


def plain(text: str) -> str:
    return re.sub(r"[\W_]+", "", text).casefold()


def gaps(record: dict, fields) -> list[str]:
    """The fields without a value. Such a claim needs a person, whatever its confidence says."""
    return [name for name in fields if record.get(name) is None or not str(record[name]).strip()]


def wrong_fields(claim: Labelled) -> list[str]:
    return [name for name, truth in claim.truth.items() if not same(claim.record.get(name), truth)]


def weakest(record: dict, fields) -> tuple[float, str]:
    """(confidence, field) of the field Claude is least sure of. Anything but a number from 0 to 1 counts as 0."""
    given = record.get("confidence")
    given = given if isinstance(given, dict) else {}
    return min((given[name] if is_number(given.get(name)) and 0 <= given[name] <= 1 else 0.0, name) for name in fields)


@dataclass
class Score:
    """One claim type, measured on its labelled claims."""
    claims: int
    right: int
    stated: float  # the average confidence Claude gave

    @property
    def accuracy(self) -> float:
        return self.right / self.claims if self.claims else 0.0

    @property
    def gap(self) -> int:
        """The calibration error in percentage points: how far apart "how sure" and "how often right" are."""
        return round(100 * abs(self.stated - self.accuracy))


#   Good practice: compare the confidence the model states with how often it is actually right, type by type, before you let that confidence skip a person's review.

#   Bad practice: taking a stated 0.94 to mean 94% right: for one type the model may be right far less often, and those mistakes go through unchecked.

# We define score(): it measures one claim type on its labelled claims and returns a Score (-> Score): how many, how many right, and the confidence stated.
def score(claims: list[Labelled]) -> Score:
    # Step 3:

    # We count the claims with no wrong field (sum adds 1 for each True): a claim is right only when all its fields are right.
    right = sum(not wrong_fields(claim) for claim in claims)

    # weakest(record, fields) gives the confidence of the field the model was least sure of, so a sure make can't hide a doubtful amount; we average it (max(..., 1) avoids dividing by 0).
    stated = sum(weakest(claim.record, claim.truth)[0] for claim in claims) / max(len(claims), 1)

    # We return the Score; its gap is then the calibration error: how far the stated confidence is from the share that was right, in points.
    return Score(len(claims), right, stated)


#   Good practice: count the model's mistakes field by field and name their kinds before you change the prompt, so each fix targets a mistake that really happens.

#   Bad practice: rewriting the prompt from one accuracy number: you guess at the cause, and the new instructions may not touch the real mistakes.

# We define wrong_per_field(): it counts, for each field, how many claims got it wrong, and returns a Counter (-> Counter).
def wrong_per_field(claims: list[Labelled]) -> Counter:
    # Step 4:

    # We go through every claim and every field wrong_fields() finds wrong in it, and Counter counts each field's name (the brackets are a short for loop).
    return Counter(name for claim in claims for name in wrong_fields(claim))


def by_confidence(claims: list[Labelled], edges=((0.90, 0.92), (0.93, 0.95), (0.96, 1.0))) -> dict[tuple, Score]:
    """The calibration curve as a small table: {(from, to): the score of the claims in that band}."""
    sure = [(round(weakest(claim.record, claim.truth)[0], 2), claim) for claim in claims]
    return {(low, high): score([claim for value, claim in sure if low <= value <= high]) for low, high in edges}
