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


def score(claims: list[Labelled]) -> Score:
    # Step 3: Score each claim type against what a person read.
    #   Why: a type's own accuracy shows what the average hides.
    #   - Next to it goes the confidence Claude gave.
    #   - When the two are far apart, the confidence can't be used as is.
    right = sum(not wrong_fields(claim) for claim in claims)
    stated = sum(weakest(claim.record, claim.truth)[0] for claim in claims) / max(len(claims), 1)
    return Score(len(claims), right, stated)


def wrong_per_field(claims: list[Labelled]) -> Counter:
    # Step 4: Count the wrong claims field by field.
    #   Why: "78% right" says something is wrong; the field says what.
    #   - So it says which kind of example the prompt needs.
    return Counter(name for claim in claims for name in wrong_fields(claim))


def by_confidence(claims: list[Labelled], edges=((0.90, 0.92), (0.93, 0.95), (0.96, 1.0))) -> dict[tuple, Score]:
    """The calibration curve as a small table: {(from, to): the score of the claims in that band}."""
    sure = [(round(weakest(claim.record, claim.truth)[0], 2), claim) for claim in claims]
    return {(low, high): score([claim for value, claim in sure if low <= value <= high]) for low, high in edges}
