"""
The insurer's own documents: three policies, claim forms, letters and reports, each as plain text.

A policy's number is also its document number. policy_terms() reads a policy's text and nothing else, so a limit that a
tool returns can be shown word for word in the document. `about` stands in for a summary that a model would write.
"""

from __future__ import annotations

import re

from backend import store

DOCUMENTS = {
    "LT-204": {
        "title": "Travel policy LT-204, Ines Duarte",
        "about": "The travel policy of Ines Duarte, valid for one year. It says what is covered, and what is not.",
        "text": "Larkway Travel Insurance, policy LT-204. Insured: Ines Duarte. Valid from 2026-03-01 to 2027-02-28.\n"
                "Section 1, medical: up to $250,000 per trip. Deductible $150. Not covered: treatment planned before the trip.\n"
                "Section 2, baggage: up to $2,000 per trip. Deductible $75. Not covered: cash, and bags left unattended.\n"
                "Section 3, cancellation: up to $4,000 per trip. Deductible $100. Not covered: a change of mind.\n"
                "Section 4, delay: up to $300 per trip. Deductible $0. Not covered: a delay known before the booking."},
    "LT-207": {
        "title": "Travel policy LT-207, Marek Novak",
        "about": "The travel policy of Marek Novak, valid for one year. It says what is covered, and what is not.",
        "text": "Larkway Travel Insurance, policy LT-207. Insured: Marek Novak. Valid from 2026-05-01 to 2027-04-30.\n"
                "Section 1, medical: up to $100,000 per trip. Deductible $250. Not covered: treatment planned before the trip.\n"
                "Section 2, baggage: up to $1,200 per trip. Deductible $100. Not covered: cash, and bags left unattended.\n"
                "Section 3, cancellation: up to $2,500 per trip. Deductible $150. Not covered: a change of mind."},
    "LT-211": {
        "title": "Travel policy LT-211, Aisha Rahman",
        "about": "The travel policy of Aisha Rahman, valid for one year. It says what is covered, and what is not.",
        "text": "Larkway Travel Insurance, policy LT-211. Insured: Aisha Rahman. Valid from 2026-08-01 to 2027-07-31.\n"
                "Section 1, medical: up to $250,000 per trip. Deductible $150. Not covered: treatment planned before the trip.\n"
                "Section 2, baggage: up to $1,500 per trip. Deductible $75. Not covered: cash, and bags left unattended.\n"
                "Section 3, cancellation: up to $4,000 per trip. Deductible $100. Not covered: a change of mind.\n"
                "Section 4, delay: up to $200 per trip. Deductible $0. Not covered: a delay known before the booking."},
    "DOC-31": {
        "title": "Claim form TC-118",
        "about": "Ines Duarte asks for the value of a suitcase that the airline lost on a flight to Porto.",
        "text": "Claim form TC-118, Ines Duarte. My suitcase was checked in for flight TA214 to Porto on 2026-11-12 and never "
                "came back. It was bought in May 2024. I ask for $640."},
    "DOC-32": {
        "title": "Letter from Tern Air to Ines Duarte",
        "about": "The airline writes that it could not find a suitcase and has ended the search.",
        "text": "Tern Air to Ines Duarte, 2026-11-19. Your suitcase from flight TA214 was not found. The search has ended. "
                "We pay nothing before your insurer has decided. Our reference is TA-7731."},
    "DOC-33": {
        "title": "Report of a clinic in Porto",
        "about": "A clinic in Porto treated Ines Duarte for a broken wrist after a fall. She paid the clinic herself.",
        "text": "Clinic report, Porto, 2026-11-15. Ines Duarte fell on wet steps. Her left wrist is broken and was put in a "
                "cast. The cast comes off after five weeks. The patient has paid $920."},
    "DOC-34": {
        "title": "Claim form TC-127",
        "about": "Aisha Rahman asks for the cost of meals and a taxi after her flight left late.",
        "text": "Claim form TC-127, Aisha Rahman. Flight TA214 on 2026-11-12 left more than seven hours late because of a "
                "strike at Porto airport. I ask for $90 for meals and a taxi."},
    "DOC-35": {
        "title": "Notice from Porto airport",
        "about": "The airport tells airlines that its ground staff will stop work for a day and that flights will be late.",
        "text": "Notice to airlines, 2026-11-11. The ground staff of Porto airport is on strike on 2026-11-12. Expect long "
                "delays all day."},
}

VALID = re.compile(r"Valid from (\S+) to (\d{4}-\d\d-\d\d)")
SECTION = re.compile(r"Section \d+, (\w+): up to \$([\d,]+) per trip\. Deductible \$([\d,]+)\. Not covered: ([^\n]+)\.")


def in_force(document_id: str) -> dict:
    """A document with the text that counts today."""
    doc = DOCUMENTS[document_id]
    return {**doc, "text": store.AMENDED.get(document_id, doc["text"])}


def document(document_id: str) -> dict:
    if document_id not in DOCUMENTS:
        raise LookupError(f"no document {document_id}")
    store.READS.append(document_id)
    return {"document_id": document_id, **in_force(document_id)}


def amend(policy_id: str, was: str, now: str) -> None:
    """The customer changes the cover: from this moment on the policy says something else."""
    if policy_id not in store.POLICIES:
        raise LookupError(f"no policy {policy_id}")
    text = in_force(policy_id)["text"]
    if text.count(was) != 1:
        raise ValueError(f"{policy_id} doesn't say {was!r} exactly once")
    store.AMENDED[policy_id] = text.replace(was, now)


def policy_terms(policy_id: str) -> dict:
    """What a policy says, taken from its text: when it is valid, and for each cover the limit, the deductible, what is
    not covered and the sentence itself."""
    if policy_id not in store.POLICIES:
        raise LookupError(f"no policy {policy_id}")
    text = document(policy_id)["text"]
    starts, ends = VALID.search(text).groups()
    dollars = lambda amount: int(amount.replace(",", ""))
    return {"policy_id": policy_id, "starts": starts, "ends": ends,
            "covers": {m[1]: {"limit": dollars(m[2]), "deductible": dollars(m[3]), "not_covered": m[4], "source_quote": m[0]}
                       for m in SECTION.finditer(text)}}


def search(query: str) -> list[dict]:
    """The documents that hold every word of the query, each with the first sentence that has one of them. Words of up to
    three letters (at, the, of) don't count, unless there are no others."""
    asked = re.findall(r"\w[\w-]*", query.lower())
    if not asked:  # an empty list would say "no document mentions it", and nothing was asked
        raise ValueError(f"the query {query!r} has no words")
    asked = [w for w in asked if len(w) > 3] or asked
    found = []
    for document_id in DOCUMENTS:
        doc = in_force(document_id)
        everything = f"{document_id} {doc['title']} {doc['text']}".lower()
        if all(re.search(rf"\b{re.escape(w)}\b", everything) for w in asked):
            sentences = re.split(r"(?<=\.)\s+", doc["text"])
            line = next((s for s in sentences if any(w in s.lower() for w in asked)), sentences[0])
            found.append({"document_id": document_id, "title": doc["title"], "sentence": line})
    return found
