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


#   Good practice: send the original input, the model's failed answer and the exact errors in a retry, and ask it to keep what the source really says.

#   Bad practice: retrying with the document alone, or the errors alone: the model can't see what it got wrong, or may change a number just to make the sum fit.

# We define retry_prompt(): it builds the retry's text: the document with its examples, the failed record and the exact errors (-> str).
def retry_prompt(document: str, record: dict, errors: list[str]) -> str:
    # Step 4:

    # We return one text: with_examples(document), the failed record as JSON (json.dumps) in <failed_record> tags, the errors one per line in <errors> tags, and what to do.
    return (f"{with_examples(document)}\n\nAn earlier record failed our checks.\n"
            f"<failed_record>{json.dumps(record)}</failed_record>\n"
            "<errors>\n" + "\n".join(errors) + "\n</errors>\n"
            "Read the document again and correct what was misread. If the document really says this, keep it as it is.")


# We define extract_checked(): it extracts, checks, and retries while a retry can help, giving a Checked (-> Checked); a night's batch (batch/nightly.py) brings the first record along.
def extract_checked(client, document: str, tools: list[dict] | None = None, record: dict | None = None,
                    max_retries: int = MAX_RETRIES, log=quiet) -> Checked:
    # We start with no retries and no errors from an earlier try.
    retries, last_errors = 0, []

    # We try the whole path; when a reply gives no usable record, extract() raises NoRecord and the except part at the end runs.
    try:
        #   Good practice: treat output that fits the schema as unchecked: tool use and strict schemas guarantee the shape, not that the values are right.

        #   Bad practice: accepting a record because it fits the schema: a wrong total is still a number in a number field, and it goes straight through.

        # Step 1:

        # We keep the record the batch brought, or else (or) extract one with with_examples(document) and the tools.
        record = record or extract(client, with_examples(document), tools)

        # The log shows the total and the PO number, the two values the checks below look at.
        log(f"[1]   total {record['total']}, PO {record['po_number']}")

        # We check and retry until one of the returns below ends the loop.
        while True:
            # validate(record, document) gives two lists: errors a retry may fix, and gaps it can't.
            fixable, missing = validate(record, document)

            # We log each fixable error under step [2].
            for error in fixable:
                log(f"[2]   {error}")

            # We log each gap under step [3].
            for gap in missing:
                log(f"[3]   {gap}")

            #   Good practice: stop retrying when no fixable error is left, the same errors come back or a set limit is reached, and hand the rest to a person.

            #   Bad practice: retrying until the checks pass: a document whose own sum is wrong never passes, and every retry costs another call for the same errors.

            # Step 5:

            # problems is every error and gap together.
            problems = fixable + missing

            # With no problem left the record passed: we return it as "fixed by a retry" if there was one, else "passed the checks" (if ... else).
            if not problems:
                return Checked(record, "fixed by a retry" if retries else "passed the checks", problems, retries)

            # Only gaps are left, and no retry can fill a value the document doesn't have, so a person fills it.
            if not fixable:
                return Checked(record, "a person fills the gap", problems, retries)

            # The same errors twice usually mean the document itself is wrong or unreadable, so a person decides.
            if fixable == last_errors:
                return Checked(record, "same errors twice, so a person decides", problems, retries)

            # After max_retries retries, whatever errors are left go to a person to correct.
            if retries >= max_retries:
                return Checked(record, "errors left, so a person corrects them", problems, retries)

            # We count one more retry and keep these errors, to see whether the same ones come back.
            retries, last_errors = retries + 1, fixable

            # We log the retry's number and what it sends.
            log(f"[4]   retry {retries}: document + failed record + errors")

            # We extract again with retry_prompt(document, record, fixable): the document, the failed record and the errors.
            record = extract(client, retry_prompt(document, record, fixable), tools)
    except NoRecord as why:
        # An earlier record is kept, so the person starts from there; the problems are the last errors plus the reason (`*` lays the list out item by item).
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
