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

    #   Good practice: treat the model's stated confidence as a raw score: set each field's threshold from labelled answers that show how often the model is right at that score.

    #   Bad practice: reading a stated 0.95 as "95% right" and letting such values skip review: the model can be very sure of values it often gets wrong.

    # We define threshold(): it works out the lowest confidence above which this segment's values are right often enough, from its labels; None when there is none.
    def threshold(self, segment) -> float | None:
        # Step 4:

        # self.newest(segment) gives the segment's newest labels, each (confidence, right); sorted() puts them in order of confidence, lowest first.
        labels = sorted(self.newest(segment))

        # Each confidence that occurs is tried as the limit, lowest first (a set holds each once); the first that passes is the threshold.
        for limit in sorted({confidence for confidence, _ in labels}):
            # above is every label at or over the limit (label[0] is its confidence).
            above = [label for label in labels if label[0] >= limit]

            # nearest is the FEWEST (20) of them closest to the limit ([:FEWEST] takes the first 20 of the sorted list).
            nearest = above[:FEWEST]

            # There must be 20, the 20th must lie within NEAR (0.2) of the limit, and both groups must reach GOAL right by accuracy(); then the limit is the threshold.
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


#   Good practice: let a value skip human review only where its own field and kind of document has a measured threshold; anything unmeasured goes to a person.

#   Bad practice: reusing a threshold learned on one kind of form for another, or for a new kind with no labels: unmeasured values go on unchecked.

# We define doubtful(): it returns the values that a person has to check, as a list.
def doubtful(values: list[Value], thresholds: dict) -> list[Value]:
    # Step 5:

    # We keep each value that is missing, whose segment has no threshold (get() gives None), or whose confidence is below its threshold (the brackets are a short for loop).
    return [v for v in values if v.value is None or thresholds.get(v.segment) is None or v.confidence < thresholds[v.segment]]


def accuracy(labels: list[tuple[float, bool]]) -> float:
    return sum(right for _, right in labels) / len(labels) if labels else 0.0


def stated(labels: list[tuple[float, bool]]) -> float:
    """How sure Claude was on average."""
    return sum(confidence for confidence, _ in labels) / len(labels) if labels else 0.0
