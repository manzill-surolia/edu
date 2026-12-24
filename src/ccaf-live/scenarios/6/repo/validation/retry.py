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


#   Good practice: send the original input, Claude's failed answer and the exact errors in a retry, and ask it to keep what the source really says.

#   Bad practice: retrying with the document alone, or the errors alone: Claude can't see what it got wrong, or may change a number just to make the sum fit.

def retry_prompt(document: str, record: dict, errors: list[str]) -> str:
    # Step 4:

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
        #   Good practice: treat output that fits the schema as unchecked: tool use and strict schemas guarantee the shape, not that the values are right.

        #   Bad practice: accepting a record because it fits the schema: a wrong total is still a number in a number field, and it goes straight through.

        # Step 1:

        record = record or extract(client, with_examples(document), tools)
        # The log shows the total and the PO number, the two values the checks below look at.
        log(f"[1]   total {record['total']}, PO {record['po_number']}")

        while True:
            fixable, missing = validate(record, document)
            for error in fixable:
                log(f"[2]   {error}")
            for gap in missing:
                log(f"[3]   {gap}")

            #   Good practice: stop retrying when no fixable error is left, the same errors come back or a set limit is reached, and hand the rest to a person.

            #   Bad practice: retrying until the checks pass: a document whose own sum is wrong never passes, and every retry costs another call for the same errors.

            # Step 5:

            problems = fixable + missing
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
