"""What a confidence is worth, per kind of form and field.

It is measured with forms that people have read.
  - A "segment" is one field on one kind of form,
    such as the income on handwritten forms.
  - Every segment gets its own accuracy and its own threshold.
  - Nobody types a threshold in: it belongs to one prompt, one model
    and one set of labels.
"""

from __future__ import annotations

from backend.loan_forms import DAY
from review.read_form import FIELDS, Value

GOAL = 0.98  # how many of the values that no person sees have to be right
FEWEST = 20  # labels above a threshold. With fewer, a good result can be luck
NEAR = 0.2  # how far above a threshold these 20 may lie. One lucky guess far below them is no proof
NEWEST = 50  # labels of a segment that count, so that old forms can't outvote new ones
SEGMENTS = [(kind, field) for kind in DAY for field in FIELDS]


def same(value, paper) -> bool:
    """Is the value what stands on the paper? In words, capital letters and spaces don't matter."""
    if isinstance(value, str) and isinstance(paper, str):
        return value.casefold().split() == paper.casefold().split()
    return value == paper


class Labels:
    """Values that a person has compared with the paper: how sure was Claude, and was it right?"""

    def __init__(self):
        self.checked: dict[tuple[str, str], list[tuple[float, bool]]] = {}

    def add(self, value: Value, paper) -> bool:
        """Returns whether it was right. A missing value always goes to a person, so it says nothing about a threshold."""
        right = same(value.value, paper)
        if value.value is not None:
            self.checked.setdefault(value.segment, []).append((value.confidence, right))
        return right

    def start_again(self, segment, keep: int) -> None:
        """Only the newest `keep` labels stay: the older ones don't describe today's forms any more."""
        self.checked[segment] = self.checked[segment][-keep:]

    def newest(self, segment) -> list[tuple[float, bool]]:
        return self.checked.get(segment, [])[-NEWEST:]

    def everything(self) -> list[tuple[float, bool]]:
        return [label for segment in self.checked for label in self.newest(segment)]

    def threshold(self, segment) -> float | None:
        # Step 4: Set each segment's threshold: field-level confidence scores calibrated using labeled validation sets.
        #
        #   Claude says about 0.95 for handwritten incomes, which were right only 60% of the time: a confidence means nothing until labels show how often it is right. For routing review attention, each segment needs the lowest confidence above which its labelled values reach GOAL, 98% right.
        #
        #   Good practice: treat Claude's stated confidence as a raw score: set each field's threshold from labelled answers that show how often Claude is right at that score.
        #   Bad practice: reading a stated 0.95 as "95% right" and letting such values skip review: Claude can be very sure of values it often gets wrong.
        #
        #   The labels nearest the threshold must reach the goal too, so a bad group just above it can't hide in a good average: Labels.threshold(segment) returns the threshold, or None.
        # self.newest(segment) is this segment's newest 50 labels, here sorted by confidence.
        labels = sorted(self.newest(segment))
        # Each confidence that occurs is tried as the limit, lowest first; the first that passes is the threshold.
        for limit in sorted({confidence for confidence, _ in labels}):
            # above is every label at or over the limit; nearest is the FEWEST (20) of them closest to it.
            above = [label for label in labels if label[0] >= limit]
            nearest = above[:FEWEST]
            # The nearest must lie within NEAR (0.2) of the limit, and both groups must reach GOAL right.
            if (len(nearest) == FEWEST and nearest[-1][0] - limit <= NEAR
                    and accuracy(nearest) >= GOAL and accuracy(above) >= GOAL):
                return limit
        # No limit passes: wrong values are as sure as right ones, so this segment gets no threshold.
        return None

    def thresholds(self) -> dict[tuple[str, str], float | None]:
        return {segment: self.threshold(segment) for segment in self.checked}

    def risk(self, segment, threshold: float | None) -> float:
        """How often values of this segment that a person has to check were wrong so far. With no label at all: one in two."""
        rights = [right for confidence, right in self.newest(segment) if threshold is None or confidence < threshold]
        return (rights.count(False) + 1) / (len(rights) + 2)

    def why(self, value: Value, thresholds: dict) -> str:
        """Why a person looks at this value. Whoever knows how such values go wrong looks closer."""
        threshold, rights = thresholds.get(value.segment), [right for _, right in self.newest(value.segment)]
        if value.value is None:
            return "Claude has no value"
        if threshold is None:
            return f"{value.confidence:.2f}, but {rights.count(False)} of {len(rights)} were wrong" if rights else "never measured"
        return f"{value.confidence:.2f}, needs {threshold:.2f}" if value.confidence < threshold else f"{value.confidence:.2f}, sample"


def doubtful(values: list[Value], thresholds: dict) -> list[Value]:
    """The values that a person has to check."""
    # Step 5: Compare each value with its own segment's threshold, before automating high-confidence extractions.
    #
    #   A threshold learned for the income on online forms says nothing about handwritten ones, and a new kind of form has no labels at all. Validating accuracy by document type and field segment comes first, so a value goes on by itself only where its own segment was measured.
    #
    #   Good practice: let a value skip human review only where its own field and kind of document has a measured threshold; anything unmeasured goes to a person.
    #   Bad practice: reusing a threshold learned on one kind of form for another, or for a new kind with no labels: unmeasured values go on unchecked.
    #
    #   So a segment without a threshold sends its values to a person, however sure Claude is: doubtful(values, thresholds) returns the values that a person has to check.
    # A value is doubtful when Claude has none, its segment has no threshold, or its confidence is under thresholds[v.segment].
    return [v for v in values if v.value is None or thresholds.get(v.segment) is None or v.confidence < thresholds[v.segment]]


def accuracy(labels: list[tuple[float, bool]]) -> float:
    return sum(right for _, right in labels) / len(labels) if labels else 0.0


def stated(labels: list[tuple[float, bool]]) -> float:
    """How sure Claude was on average."""
    return sum(confidence for confidence, _ in labels) / len(labels) if labels else 0.0
