"""
The folder of one long claim, CL-313: five documents, and the newer versions that come in while the claim is open.

A storm soaked the printing press of a small print shop. On Wednesday the assessor opens the press and finds more damage,
so his report and both prices are replaced. On Thursday the customer corrects a year. The folder always hands out the
newest version. It tells nobody that a document was replaced: whoever read the old one has to compare the versions.

Which version is in the folder stands in NEW_VERSIONS in store.py, so that reset() puts the first ones back.
"""

from __future__ import annotations

from backend import store

CLAIM_ID = "CL-313"
STANDSTILL = 100.00  # dollars for each day that the machine doesn't run, as the policy says it

VERSIONS = {
    "STATEMENT": [
        {"date": "2026-12-14", "title": "Statement of the customer, Ivan Petrov", "lines": [
            "The storm broke the skylight in the night to 2026-12-13. Rain ran into the printing press.",
            "I bought the press new in December 2022.",
            "4,000 school calendars wait for this press. They are due on 2027-01-08."]},
        {"date": "2026-12-17", "title": "Statement of the customer, Ivan Petrov, corrected", "lines": [
            "The storm broke the skylight in the night to 2026-12-13. Rain ran into the printing press.",
            "I had the year wrong. I bought the press new in December 2023, the bill is enclosed.",
            "4,000 school calendars wait for this press. They are due on 2027-01-08."]}],
    "POLICY": [
        {"date": "2025-01-01", "title": "Policy P-26, the part on machines", "lines": [
            "Repair: the policy pays the whole repair.",
            "Replacement: the policy pays the price of a new machine, less 10% for each year of use.",
            f"Standstill: the policy pays ${STANDSTILL:,.2f} for each day until a machine runs again."]}],
    "REPORT": [
        {"date": "2026-12-14", "title": "Report of the assessor", "lines": [
            "The motor is wet and has to be replaced.",
            "The rollers are dry. The press can be repaired."]},
        {"date": "2026-12-16", "title": "Report of the assessor, after he opened the press", "lines": [
            "The motor is wet and has to be replaced.",
            "The rollers have rusted and have to be replaced too. The press can still be repaired."]}],
    "QUOTE": [
        {"date": "2026-12-14", "title": "Quote of Keller Machines for the repair", "lines": [
            "A new motor, work included: $4,200.00",
            "The press runs again after 10 days."]},
        {"date": "2026-12-16", "title": "Quote of Keller Machines for the repair", "lines": [
            "A new motor and new rollers, work included: $9,800.00",
            "The press runs again after 30 days."]}],
    "OFFER": [
        {"date": "2026-12-14", "title": "Offer of a dealer for the same press, new", "lines": [
            "The press, set up in the shop: $20,000.00",
            "Delivery takes 25 days."]},
        {"date": "2026-12-16", "title": "Offer of a dealer for the same press, new", "lines": [
            "The press, set up in the shop: $20,000.00",
            "One is in stock now. Delivery takes 5 days."]}],
}
NAMES = tuple(VERSIONS)
NEWS = {"Wednesday": ("REPORT", "QUOTE", "OFFER"), "Thursday": ("STATEMENT",)}  # what is replaced in the morning of which day


def version(name: str) -> int:
    """The version that is in the folder now."""
    if name not in VERSIONS:
        raise LookupError(f"no document called {name}; there are {', '.join(NAMES)}")
    return store.NEW_VERSIONS.get(name, 1)


def document(name: str) -> dict:
    """A document as it is now, with its version."""
    number = version(name)
    return {"document": name, "version": number, **VERSIONS[name][number - 1]}


def as_text(name: str) -> str:
    """The same as plain text, for a message."""
    found = document(name)
    return "\n".join([f"{name}, version {found['version']}, {found['date']}: {found['title']}", *(f"- {line}" for line in found["lines"])])


def new_day(day: str) -> tuple[str, ...]:
    """The morning of a day: the newer versions come in. Returns the names of the documents that were replaced."""
    for name in NEWS[day]:
        store.NEW_VERSIONS[name] = version(name) + 1
    return NEWS[day]
