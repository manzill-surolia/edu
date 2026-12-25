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

# Names for the types below, from the inside out.
# One segment: a kind of form and a field, ("handwritten", "income").
Segment = tuple[str, str]

# One label: how sure the model was, and was it right: (0.95, True).
Label = tuple[float, bool]

# Several labels, in a list.
LabelList = list[Label]

# Each segment -> its labels: {("printed", "since"): [label, label]}
LabelsBySegment = dict[Segment, LabelList]

# Each segment -> its threshold, or None: {("printed", "since"): 0.92}
Thresholds = dict[Segment, float | None]


def same(value, paper) -> bool:
    """Is the value what stands on the paper? In words, capital letters and spaces don't matter."""
    if isinstance(value, str) and isinstance(paper, str):
        return value.casefold().split() == paper.casefold().split()
    return value == paper


class Labels:
    """Values that a person has compared with the paper: how sure was Claude, and was it right?"""

    def __init__(self):
        self.checked: LabelsBySegment = {}

    def add(self, value: Value, paper) -> bool:
        """Returns whether it was right. A missing value always goes to a person, so it says nothing about a threshold."""
        right = same(value.value, paper)
        if value.value is not None:
            self.checked.setdefault(value.segment, []).append((value.confidence, right))
        return right

    def start_again(self, segment, keep: int) -> None:
        """Only the newest `keep` labels stay: the older ones don't describe today's forms any more."""
        self.checked[segment] = self.checked[segment][-keep:]

    def newest(self, segment) -> LabelList:
        return self.checked.get(segment, [])[-NEWEST:]

    def everything(self) -> LabelList:
        return [label for segment in self.checked for label in self.newest(segment)]

    #   Good practice: treat the model's stated confidence as a raw score: set each field's threshold from labelled answers that show how often the model is right at that score.

    #   Bad practice: reading a stated 0.95 as "95% right" and letting such values skip review: the model can be very sure of values it often gets wrong.

    # threshold(): finds the lowest confidence that is safe for a segment.
    #   def threshold(...)  makes a function with this name
    #   self                the Labels object it works on
    #   segment             input: a kind of form and a field,
    #                       ("handwritten", "income")
    #   -> float | None     returns the threshold, such as 0.92, or None
    #                       when no confidence is safe
    def threshold(self, segment) -> float | None:
        # Step 4:

        # The segment's labels, in order of confidence, the lowest first.
        #   self.newest(segment)  its newest labels, 50 at most, each
        #                         (confidence, right): (0.95, True)
        #   sorted(...)           a new list, the lowest confidence first
        labels = sorted(self.newest(segment))

        # We try each confidence that occurs as the limit, the lowest first.
        #   {... for ... in labels}  makes a set: each confidence once
        #   confidence, _            takes a label apart into two names;
        #                            "_" is the part that we don't use
        #   sorted(...)              the set as a list, the lowest first
        for limit in sorted({confidence for confidence, _ in labels}):
            # We start an empty list, above, for the labels at or over the limit.
            above = []

            # We go through the sorted labels, the lowest confidence first.
            for label in labels:
                # If the label's confidence (label[0], its first part) is at or over the limit, we append the label to above.
                if label[0] >= limit:
                    above.append(label)

            # A slice: the labels of above that lie closest to the limit.
            #   above[:FEWEST]  the first 20 of the sorted list, or all
            #                   of it when it has fewer
            nearest = above[:FEWEST]

            # A limit must pass four tests; the first limit that does is the threshold.
            #   len(nearest) == FEWEST     there are 20 labels to judge by
            #   nearest[-1][0]             the 20th label's confidence
            #   ... - limit <= NEAR        at most 0.2 over the limit
            #   accuracy(nearest) >= GOAL  at least 98% of the 20 were right
            #   accuracy(above) >= GOAL    and at least 98% of all in above
            #   return limit               the threshold: we stop here
            if (len(nearest) == FEWEST and nearest[-1][0] - limit <= NEAR
                    and accuracy(nearest) >= GOAL and accuracy(above) >= GOAL):
                return limit

        # No limit passes: wrong values are as sure as right ones, so this segment gets no threshold.
        return None

    def thresholds(self) -> Thresholds:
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

# doubtful(): picks the values that a person has to check.
#   def doubtful(...)    makes a function with this name
#   values: list[Value]  input: the values read from one form
#   thresholds: dict     input: each segment -> its threshold, or None
#   -> list[Value]       returns the values to check, in a new list
def doubtful(values: list[Value], thresholds: dict) -> list[Value]:
    # Step 5:

    # We start an empty list, to_check, for the values that a person has to check.
    to_check = []

    # We go through the form's values, in their order.
    for value in values:
        # We test three things in turn (if, elif, elif); the first one that is true sends the value to a person, and one is enough.
        if value.value is None:
            # 1. The model found no value (None), so we append it to to_check.
            to_check.append(value)
        elif thresholds.get(value.segment) is None:
            # 2. Its own field and kind of form has no threshold (never measured, or no confidence was safe), so we append it.
            to_check.append(value)
        elif value.confidence < thresholds[value.segment]:
            # 3. The model is less sure than the threshold of its own field and kind of form, so we append it.
            to_check.append(value)

    # We return the values to check, in the order of the form.
    return to_check


def accuracy(labels: LabelList) -> float:
    return sum(right for _, right in labels) / len(labels) if labels else 0.0


def stated(labels: LabelList) -> float:
    """How sure Claude was on average."""
    return sum(confidence for confidence, _ in labels) / len(labels) if labels else 0.0
