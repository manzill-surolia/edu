"""For extraction/pipeline.py: what a scripted Claude records for the four reports.

FIRST acts out the case study: two figures are misread, one report has no expenses and no net income yet, and one report
is read correctly but doesn't add up itself. AFTER_ERROR holds the answers to the error feedback."""

from claude_env import reply, tool_use
from schemas.financial_tool import FIELDS


def record(*figures, flags=(), confidence="high") -> dict:
    """One record. The three figures come first; Claude's own sum is worked out like a careful reader would."""
    revenue, expenses, _ = figures
    own_sum = None if None in (revenue, expenses) else revenue - expenses
    return dict(zip(FIELDS, (*figures, own_sum, list(flags), confidence)))


def call(*figures, call_id="t1", **rest):
    return reply("tool_use", tool_use(call_id, "extract_financial_data", record(*figures, **rest)))


FIRST = {
    "FR-101": call(5_000_000, 3_000_000, 1_500_000),  # net income of the year before, from the next column
    "FR-102": call(7_900_000, 6_102_000, 2_315_000),  # product revenue instead of total revenue
    "FR-103": call(3_640_000, None, None),
    "FR-104": call(6_200_000, 4_700_000, 1_400_000),  # as printed: the report itself is wrong
}
AFTER_ERROR = {
    "FR-101": call(5_000_000, 3_000_000, 2_000_000, call_id="t2"),
    "FR-102": call(8_417_000, 6_102_000, 2_315_000, call_id="t2"),
    "FR-104": call(6_200_000, 4_700_000, 1_400_000, call_id="t2", flags=["The report prints 1,400,000, but its own figures give 1,500,000."]),
}
ONE_TRY = list(FIRST.values())
WITH_RETRY = [answer for report_id in FIRST for answer in (FIRST[report_id], AFTER_ERROR.get(report_id)) if answer]
