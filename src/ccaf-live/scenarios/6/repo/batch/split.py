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


#   Good practice: join the parts' results into one before you check them, after splitting an input too long for the model's context window: only the whole adds up.

#   Bad practice: checking or posting each page's record on its own: lines without their total, or a total without its lines, fail the checks or look like separate bills.

# join(): takes the pages' records out of records and makes the whole document's record from them.
#   def join(...)             makes a function with this name; run_night()
#                             in batch/nightly.py runs it
#   doc_id: str               input: the split document's id, "MS-900"
#   page_ids: list[str]       input: its pages' custom_ids,
#                             ["MS-900-p1", "MS-900-p2"]
#   records: dict[str, dict]  input: each custom_id -> its record, the
#                             night's records so far
#   log=quiet                 where the log goes; quiet writes it nowhere
#   -> dict | None            returns the whole record, or None when a
#                             page is missing
def join(doc_id: str, page_ids: list[str], records: dict[str, dict], log=quiet) -> dict | None:
    # Step 6:

    # We start an empty list found, for the pages' records.
    found = []

    # We go through the pages' custom_ids in their order.
    for page_id in page_ids:
        # If records has a record for this page, we take it out with pop() and add it to found; a page with none is skipped.
        if page_id in records:
            found.append(records.pop(page_id))

    # If every page has its record, we make one record with merge(found): all the lines and, for each field, the first page that states it.
    if len(found) == len(page_ids):
        record = merge(found)
    else:
        # If not, a page is missing, and there is no record: None.
        record = None

    # If there is a record, the log says how many lines it has.
    if record:
        outcome = f"{len(record['lines'])} lines in one record"
    else:
        # If not, the log says that a person takes the document.
        outcome = "so a person takes it"

    # We log how many of the pages were found, then the outcome: "[6] MS-900: 2 of 2 pages, 3 lines in one record".
    log(f"\n[6] {doc_id}: {len(found)} of {len(page_ids)} pages, {outcome}")

    # We return the whole record, or None.
    return record
