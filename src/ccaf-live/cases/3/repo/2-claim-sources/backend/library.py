"""
What the three research subagents can read: two web pages, two documents and a regulator's note, in memory.

Every source is INVENTED for this example (the publishers, the titles and the numbers), so don't quote it. Two of them
disagree about enrollment time, and one page has no date, as many real pages do.
"""

from __future__ import annotations

import re


def _source(url: str, title: str, publisher: str, published: str | None, text: str) -> dict:
    return {"url": url, "title": title, "publisher": publisher, "published": published, "text": text}


WEB = [
    _source("https://example.com/pilot", "Blockchain consent at three trial sites",
            "Journal of Trial Methods (peer reviewed)", "2024-03-15",
            "Three sites took patient consent on a blockchain. Enrollment delays fell from 4 weeks to 1 week. "
            "The pilot had no comparison group."),
    _source("https://example.com/quillbrook", "Quillbrook for clinical trials",
            "Quillbrook, a start-up, on its own product page", None,
            "Quillbrook puts your trial on the blockchain. Our customers enroll patients 30% faster. Book a demo today."),
]
DOCUMENTS = [
    _source("enrollment-review.pdf", "Enrollment with and without a blockchain",
            "Registry Research Quarterly (peer reviewed)", "2022-06-30",
            "p. 3: We compared 11 clinical trials that used a blockchain with 11 similar trials that did not. "
            "p. 14: Enrollment took the same time in both groups."),
    _source("sponsor-survey.pdf", "What sponsors see on the ledger",
            "Association of Trial Sponsors (industry group)", "2023-10-05",
            "p. 2: We asked 12 sponsors that keep trial data on a blockchain. "
            "p. 7: Time stamps showed 9 of 12 sponsors late changes."),
]
STUDIES = [
    _source("https://example.org/audit", "Ledgers as an audit trail in clinical trials",
            "Northland Medicines Agency (regulator)", "2023-02-20",
            "Can a blockchain be the audit trail of a clinical trial? "
            "Inspectors accept it if every entry names its author."),
]


def words_of(text: str) -> set[str]:
    """First 5 letters of each longer word, so "trial" and "trials" match."""
    return {word[:5] for word in re.findall(r"[a-z]{4,}", text.lower())}


def search(shelf: list[dict], query: str) -> list[dict]:
    """The sources of one shelf that share a word with the query. [] means: nothing matched."""
    return [dict(source) for source in shelf if words_of(query) & words_of(source["title"] + " " + source["text"])]


def document(name: str) -> dict:
    for source in DOCUMENTS:
        if source["url"] == name.strip():
            return dict(source)
    raise LookupError(f"no document called {name}")
