"""
Where the documents come from: the regulators' register and the public portal, both pretend and in memory.

Every document is INVENTED for this example, so don't quote it. A source sends its documents year by year, the oldest
first, and says how many seconds each year took. While it is busy with one year, nothing else arrives. Nobody waits in
this project: subagents/search.py adds the seconds up and stops at its limit.
"""

from __future__ import annotations

from collections.abc import Iterator

YEARS = (2020, 2021, 2022, 2023, 2024)  # the years the report is about
SECTIONS = {  # the three sections of the report. Each source files its documents under the same names
    "guidance": "what regulators ask of trial records that are kept on a blockchain",
    "payments": "rules for tokens that a trial pays to its patients",
    "inspections": "what inspectors found in trials that use a blockchain",
}
SOURCES = {
    "register": "the regulators' own register, with every document in full",
    "portal": "the public portal, with short summaries of inspections only; the newest year comes later",
}
SLOW = {("register", "guidance", 2022): 45}  # seconds: a scan of 600 pages. Every other year takes 4
NEEDS_KEY = {("register", "inspections")}  # and our key has expired


def _document(name: str, year: int, title: str, text: str) -> dict:
    return {"id": name, "title": title, "published": year, "url": f"https://example.org/{name}", "text": text}


SHELVES = {
    ("register", "guidance"): [
        _document("G-20", 2020, "Changes in trial records", "Every change must show who made it and when."),
        _document("G-21", 2021, "Time stamps in trial records", "A time stamp counts if its clock is checked every year."),
        _document("G-22", 2022, "Patients on a shared ledger", "Personal data of patients must stay off the ledger."),
        _document("G-23", 2023, "Blockchain as an audit trail", "A blockchain is accepted if every entry names its author."),
        _document("G-24", 2024, "Who answers for a ledger", "One sponsor answers for the whole ledger."),
    ],
    ("register", "payments"): [],  # the register has this shelf, and nothing was ever published on it
    ("register", "inspections"): [
        _document("I-21", 2021, "Inspections of 2021", "Inspectors passed 3 of 4 trials."),
        _document("I-23", 2023, "Inspections of 2023", "Inspectors passed 7 of 9 trials."),
        _document("I-24", 2024, "Inspections of 2024", "Inspectors passed 2 of 6 trials."),
    ],
    ("portal", "inspections"): [
        _document("P-21", 2021, "Inspections of 2021, summary", "Inspectors passed 3 of 4 trials."),
        _document("P-23", 2023, "Inspections of 2023, summary", "Inspectors passed 7 of 9 trials."),
    ],
}
PORTAL_ENDS = 2023  # the last year the portal has


def read(source: str, section: str, years: list[int]) -> Iterator[tuple[int, int, list[dict]]]:
    """Send (year, seconds, documents), one year after the other. A year without documents is an answer too."""
    for year in years:
        if (source, section) in NEEDS_KEY:
            raise PermissionError(f"the {source} refused our key for {section}: the key has expired")
        if (source, section) not in SHELVES:
            raise FileNotFoundError(f"the {source} keeps no documents on {section}")
        if source == "portal" and year > PORTAL_ENDS:
            raise FileNotFoundError(f"the {source} has no file for {year} yet")
        found = [dict(d) for d in SHELVES[source, section] if d["published"] == year]
        yield year, SLOW.get((source, section, year), 4), found


def published(section: str) -> int:
    """How many documents the register really has. For the run's comparison only: no subagent can ask this."""
    return len(SHELVES["register", section])
