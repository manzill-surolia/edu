"""For extraction/extract.py: what a scripted Claude records for the eight claims, with each schema.

RIGID acts out the case study: some dates are copied as they stand, and two are put there because the field needs a
value. FLEXIBLE is right for seven claims. For CLM-3002 it guesses, on purpose, to show that code catches it."""

from claude_env import reply, tool_use

RIGID_FIELDS = ("claimId", "claimDate", "claimAmount", "policyNumber")
FLEXIBLE_FIELDS = ("claimId", "claimDateRaw", "claimDateNormalized", "dateConfidence", "dateNote",
                   "claimAmount", "currencyCode", "policyNumber")


def call(fields: tuple, values: tuple):
    return reply("tool_use", tool_use("t1", "extract_claim", dict(zip(fields, values))))


RIGID = [call(RIGID_FIELDS, values) for values in (
    ("CLM-1001", "2024-01-15", 1250.0, "PN-88213"),
    ("CLM-1002", "2024-02-02", 480.0, "PN-88240"),  # the incident date: the form has no claim date
    ("CLM-2001", "01/15/2024", 640.0, "PN-90417"),
    ("CLM-2002", "2024-03-04", 1900.0, "PN-90433"),  # a guess: it can be April 3 as well
    ("CLM-2003", "03/04/2024", 315.0, "PN-90458"),
    ("CLM-2004", "15/01/2024", 900.0, "PN-90502"),
    ("CLM-3001", "Jan 15, 2024", None, "PN-40122"),
    ("CLM-3002", "05/06/2024", 2100.0, "PN-40177"),
)]
FLEXIBLE = [call(FLEXIBLE_FIELDS, values) for values in (
    ("CLM-1001", "2024-01-15", "2024-01-15", "certain", None, 1250.0, "USD", "PN-88213"),
    ("CLM-1002", None, None, None, "The claim date is blank. The incident date is another date.", 480.0, "USD", "PN-88240"),
    ("CLM-2001", "01/15/2024", "2024-01-15", "certain", None, 640.0, "USD", "PN-90417"),
    ("CLM-2002", "03/04/2024", None, "unclear", "March 4 or April 3: the form prints no order.", 1900.0, "USD", "PN-90433"),
    ("CLM-2003", "03/04/2024", "2024-03-04", "certain", None, 315.0, "USD", "PN-90458"),
    ("CLM-2004", "15/01/2024", "2024-01-15", "probable", None, 900.0, "EUR", "PN-90502"),
    ("CLM-3001", "Jan 15, 2024", "2024-01-15", "probable", None, None, None, "PN-40122"),
    ("CLM-3002", "05/06/2024", "2024-05-06", "certain", None, 2100.0, "USD", "PN-40177"),  # a guess, put in by hand
)]
