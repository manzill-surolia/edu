"""
Split a document that is too long, and join its pages' records again.

  - batch/failures.py splits it when a request fails as too long.
  - batch/nightly.py joins the pages once all batches are done.
"""

from __future__ import annotations

from documents.reader import pages
from extraction.extract import quiet
from schemas.tools import GATED


def split(doc_id: str, document: str) -> dict[str, str]:
    """{"MS-900-p1": the first page, ...}. The new ids are the custom_ids of the next batch."""
    return {f"{doc_id}-p{n}": page for n, page in enumerate(pages(document), 1)}


def merge(parts: list[dict]) -> dict:
    """One record from the pages of one document: all the lines, and the first page that states each field."""
    merged = {name: next((p[name] for p in parts if p[name] is not None), None) for name in parts[0]}
    # Each value keeps the confidence of the page it came from.
    sure = {name: next((p["confidence"][name] for p in parts if p[name] is not None), 0) for name in GATED}
    return merged | {"lines": [line for p in parts for line in p["lines"]], "confidence": sure}


def join(doc_id: str, page_ids: list[str], records: dict[str, dict], log=quiet) -> dict | None:
    """Takes the pages out of `records`. Returns the whole document's record, or None if a page is missing."""
    # Step 6: Join the pages again in order, after chunking documents that exceeded context limits.
    #
    #   MS-900's pages came back as records of their own: the lines are on every page, but the total is only on the last one. Only the whole record can be checked, so the pages must become one record again, and if a page is missing, a person takes the document.
    #
    #   Good practice: join the parts' results into one before you check them, after splitting an input too long for Claude's context window: only the whole adds up.
    #   Bad practice: checking or posting each page's record on its own: lines without their total, or a total without its lines, fail the checks or look like separate bills.
    #
    #   So the pages' records are taken out and merged into one record for the document: join(doc_id, page_ids, records, log) does it, with merge(parts).
    # records.pop(i) takes each page's record out, in page order, so a page never goes on as a record of its own.
    found = [records.pop(i) for i in page_ids if i in records]
    # merge(parts) keeps all the lines and, for each field, the first page that states it; with a page missing there is no record.
    record = merge(found) if len(found) == len(page_ids) else None
    log(f"\n[6] {doc_id}: {len(found)} of {len(page_ids)} pages, "
        + (f"{len(record['lines'])} lines in one record" if record else "so a person takes it"))
    return record
