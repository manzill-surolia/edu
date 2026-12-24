"""
Validate each record and retry with the errors, while a retry can help.

The checks are in validation/rules.py.
  - A retry sends the document, the failed record and the exact errors.
  - It stops when a retry can't help, and a person takes the document.

Run:
  python -m validation.retry          scripted replies, no key needed
  python -m validation.retry --live   real Claude, with your key
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from extraction.extract import NoRecord, extract, quiet
from extraction.few_shot import with_examples
from validation.rules import validate

MAX_RETRIES = 2


@dataclass
class Checked:
    """One document after the checks.

    The router (review/routing.py) takes nothing else,
    so no record gets around them.
    """
    record: dict | None
    outcome: str
    problems: list[str] = field(default_factory=list)  # what is still wrong: if anything is, a person takes it
    retries: int = 0


def retry_prompt(document: str, record: dict, errors: list[str]) -> str:
    # Step 4: Retry with the document, the failed record and its errors.
    #   Why: Claude needs all three to see what it misread.
    #   - The last sentence keeps Claude from changing a number to fit.
    #   - A prompt can't rule that out, so validate() also looks for
    #     every amount in the document.
    return (f"{with_examples(document)}\n\nAn earlier record failed our checks.\n"
            f"<failed_record>{json.dumps(record)}</failed_record>\n"
            "<errors>\n" + "\n".join(errors) + "\n</errors>\n"
            "Read the document again and correct what was misread. If the document really says this, keep it as it is.")


def extract_checked(client, document: str, tools: list[dict] | None = None, record: dict | None = None,
                    max_retries: int = MAX_RETRIES, log=quiet) -> Checked:
    """Extract, check, and retry while a retry can help.

    A night's batch (batch/nightly.py) brings the first `record` along.
    """
    retries, last_errors = 0, []
    try:
        # Step 1: Extract the record as usual.
        #   Why: it fits the schema, but that doesn't say it is right.
        record = record or extract(client, with_examples(document), tools)
        log(f"[1]   total {record['total']}, PO {record['po_number']}")

        while True:
            fixable, missing = validate(record, document)
            for error in fixable:
                log(f"[2]   {error}")
            for gap in missing:
                log(f"[3]   {gap}")

            # Step 5: Stop when a retry can't help any more.
            #   Why: retrying a document that is wrong only repeats the errors.
            #   - Stop on: nothing to fix, the same errors twice, or the limit.
            #   - The same errors twice usually mean the document itself is
            #     wrong or unreadable.
            problems = fixable + missing
            if not problems:
                return Checked(record, "fixed by a retry" if retries else "passed the checks", problems, retries)
            if not fixable:
                return Checked(record, "a person fills the gap", problems, retries)
            if fixable == last_errors:
                return Checked(record, "same errors twice, so a person decides", problems, retries)
            if retries >= max_retries:
                return Checked(record, "errors left, so a person corrects them", problems, retries)

            retries, last_errors = retries + 1, fixable
            log(f"[4]   retry {retries}: document + failed record + errors")
            record = extract(client, retry_prompt(document, record, fixable), tools)
    except NoRecord as why:  # an earlier record is kept: the person starts from there
        return Checked(record, f"no record ({why}), so a person takes it", [*last_errors, f"no record ({why})"], retries)


def main() -> None:
    from claude_env import get_client
    from demo.retry_replies import DOCS, SCRIPT
    from documents.reader import read_document
    from explain import explained

    say = explained({
        1: "The record fits the schema, but that says nothing about the values: a wrong total is a number too.",
        2: "Code found what the schema can't see. The message names the field and the numbers, so Claude knows what to check.",
        3: "Is the value in the document at all? If not, no retry can find it, and asking again would invite a made-up one.",
        4: "Claude needs all three to look again. The prompt also says to keep what is really there, even if the sum is off.",
        5: "Check and retry ends when no error is left, the same errors return or the limit is reached. A person gets the rest.",
    })
    client, results = get_client(SCRIPT), {}
    for doc_id in DOCS:
        print(f"\n    document {doc_id}")
        done = results[doc_id] = extract_checked(client, read_document(doc_id), log=say)
        say(f"[5]   {done.outcome} (retries: {done.retries})")
    to_person = [doc_id for doc_id, done in results.items() if done.problems]
    print(f"\npassed the checks: {len(results) - len(to_person)}   for a person: {', '.join(to_person) or 'none'}")


if __name__ == "__main__":
    main()
