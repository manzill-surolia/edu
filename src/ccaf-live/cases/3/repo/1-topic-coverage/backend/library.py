"""
The library behind the two search tools: 12 sources on blockchain in healthcare, in memory.

Every source is INVENTED for this example (the publishers and the numbers too), so don't quote it. Each one carries a
`label`, the domain it belongs to. The tools never return the label. It is here so that the program can measure, after
the run, which domains a report really used. On the real web nobody hands you such labels: that is why the coordinator
has to map the topic itself. Nothing here is about telemedicine or genomic data.
"""

from __future__ import annotations

import re

LABELS = ("payments", "medical records", "clinical decision support", "drug development", "regulatory compliance")


def _source(label: str, title: str, publisher: str, published: str, text: str) -> dict:
    return {"label": label, "title": title, "publisher": publisher, "published": published, "text": text}


SOURCES = {f"S-{n:02d}": source for n, source in enumerate([
    _source("payments", "Insurance claims on a shared ledger", "Northfield Insurers' Forum", "2025-04-02",
            "Insurance claims on a shared ledger were paid in 2 days instead of 19. The trial ran for a year with 6 insurers."),
    _source("payments", "What a ledger changes in hospital administration: billing", "Rivermouth Health", "2025-01-20",
            "Hospital billing offices had 31% fewer disputed invoices after both sides saw the same entry."),
    _source("payments", "Cross-border payments for treatment abroad", "Harbour Payments Institute", "2024-11-11",
            "The fees of cross-border payments for treatment abroad fell from 6% to 1.5% of the bill."),
    _source("medical records", "One medical record for five hospitals", "Eastvale Health Network", "2025-03-14",
            "Five hospitals shared one medical record per patient. Repeated blood tests fell by 18%."),
    _source("medical records", "What a ledger changes in hospital administration: files", "Rivermouth Health", "2024-09-30",
            "Every look into patient files is written to a log that nobody can change. Staff found 12 wrong accesses in a month."),
    _source("medical records", "Privacy and consent for shared records", "Lindholm Privacy Centre", "2025-05-06",
            "Patients gave or withdrew consent for shared records on a phone. 27 of 40 projects keep records off the chain."),
    _source("clinical decision support", "Alerts that doctors can trace", "Westbrook Medical School", "2025-02-18",
            "Doctors could trace each clinical alert to the guideline and the data behind it. They dismissed 22% fewer alerts."),
    _source("clinical decision support", "Shared evidence for dosing advice", "Westbrook Medical School", "2025-06-09",
            "Nine clinics share one signed set of dosing rules for decision support. A new rule reached all of them in a day."),
    _source("drug development", "Trial data that nobody can change later", "Calder Trials Unit", "2024-12-05",
            "Results of 14 clinical trials were time-stamped on a ledger. Two late changes to the study plan came to light."),
    _source("drug development", "Following a medicine from factory to ward", "Ostrava Supply Watch", "2025-03-27",
            "A drug supply ledger followed 90,000 packs from factory to ward. A recall took 4 hours instead of 3 days."),
    _source("regulatory compliance", "What an inspector accepts as an audit trail", "Marlow Compliance Review", "2025-04-22",
            "Inspectors accepted a ledger as an audit trail in 7 of 9 inspections. Two failed: nobody knew who runs it."),
    _source("regulatory compliance", "The right to erase, on a ledger that never forgets", "Lindholm Privacy Centre", "2024-10-15",
            "Privacy regulation gives patients a right to erase data. Compliance means keeping personal data off the chain."),
], 1)}
TOO_COMMON = {"block", "healt", "hospi", "patie", "ledge", "share", "that", "with", "from", "what", "data"}


def words_of(text: str) -> set[str]:
    """First 5 letters of each longer word, so "claim" and "claims" match."""
    return {word[:5] for word in re.findall(r"[a-z]{4,}", text.lower())} - TOO_COMMON


def search(query: str) -> list[dict]:
    """The sources that share two words or more with the query, best first. [] means: nothing matched."""
    wanted = words_of(query)
    found = [(len(wanted & words_of(s["title"] + " " + s["text"])), source_id) for source_id, s in SOURCES.items()]
    best = sorted((f for f in found if f[0] >= 2), key=lambda f: (-f[0], f[1]))[:4]
    return [{"source_id": i, **{k: SOURCES[i][k] for k in ("title", "publisher", "published")}} for _, i in best]


def document(source_id: str) -> dict:
    """One source with its text, and without its label."""
    if source_id not in SOURCES:
        raise LookupError(f"no source {source_id}")
    return {"source_id": source_id, **{k: v for k, v in SOURCES[source_id].items() if k != "label"}}
