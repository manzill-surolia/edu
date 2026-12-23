"""
E3.2 · Validate, retry with the error, and know when to stop
Exercise 3 · Build a Structured Data Extraction Pipeline

WHAT THE EXAM TESTS
  - A useful retry carries three things: the document, the failed extraction and the specific validation error.
  - A retry can fix a wrong format, because the right value is in the document. It can't fix a value the
    document does not contain.
  - Tracking which kind each error was tells you what to change: the prompt, the schema or the source.

EXAM TRAP
  Retrying until validation passes. When the information is absent, each extra retry is pressure to invent it.

GOOD TO KNOW
  strict: true already stops wrong types and missing keys. It also accepts "pattern", so a format you know can go in
  the tool's schema: a finished call then has that format (still check stop_reason first). The patterns are kept in
  code here so that you can watch the loop, which you still need for rules a strict schema can't hold: minimum
  values and rules across fields.

RUN
  python step2_validate_retry.py          scripted replies, no key needed
  python step2_validate_retry.py --live   real Claude repairs the broken draft
"""

from __future__ import annotations

import json
from collections import Counter

from jsonschema import Draft202012Validator

from claude_env import LIVE, get_client, reply, tool_use
from papers import PAPERS
from step1_extract import FIELDS, SCHEMA, ask, check, extract, not_in_source

MAX_RETRIES = 2

# Step 1: Rules the tool schema doesn't enforce. The first three are JSON Schema and run through jsonschema; the
# one in problems() compares two fields, so it is plain code.
RULES = {**SCHEMA, "properties": {
    **FIELDS,
    "published": {"type": ["string", "null"], "pattern": r"^\d{4}-\d{2}$"},
    "sample_size": {"type": ["integer", "null"], "minimum": 1},
    "doi": {"type": ["string", "null"], "pattern": r"^10\.\d{4,}/\S+$"}}}


def problems(found: dict, document: str) -> dict[str, tuple[str, str]]:
    """Every rule the record breaks: {field: (kind, message)}. The kind decides what a retry can do about it."""
    errors = {}
    for field in not_in_source(found, document):
        errors[field] = ("invented", f"{found[field]!r} does not appear in the document")
    for e in sorted(Draft202012Validator(RULES).iter_errors(found), key=lambda e: str(list(e.path))):
        errors[str(e.path[0]) if e.path else "record"] = ("format", e.message)
    if found.get("study_type") == "randomized_trial" and found.get("sample_size") is None:
        errors["sample_size"] = ("missing", "a randomized trial needs a sample size, but this is null")
    return errors


def retry_prompt(document: str, failed: dict, errors: dict) -> str:
    # Step 2: The retry is a complete new request. Without the document Claude can't look again, without its last
    # answer it may change good fields, and without the exact error it can only guess what was wrong.
    listed = "\n".join(f"- {field}: {message}" for field, (_, message) in errors.items())
    return (f"{ask(document)}\n\nAn earlier extraction of this document failed validation.\n"
            f"<failed_extraction>\n{json.dumps(failed, indent=1)}\n</failed_extraction>\n"
            f"<validation_errors>\n{listed}\n</validation_errors>\n"
            "Fix these fields and keep the others. If the document does not state a value, return null: do not guess.")


def extract_checked(client, paper: dict, draft: dict | None = None) -> dict:
    """Extract, validate, retry. Returns the record, what happened to each error, and the prompts sent."""
    document = paper["text"]
    found = draft or extract(client, ask(document))
    result = {"record": found, "fixed": [], "absent": [], "open": [], "prompts": []}
    if found is None:
        result["open"].append(("record", "none"))
        return result
    errors = problems(found, document)

    while errors and len(result["prompts"]) < MAX_RETRIES:
        for field, (kind, message) in errors.items():
            print(f"[1]   {field}: {message}")
        result["prompts"].append(retry_prompt(document, found, errors))
        print(f"[2]   retry {len(result['prompts'])}: document + last answer + {len(errors)} error(s)")
        again = extract(client, result["prompts"][-1])
        if again is None:
            break
        given_up = {field for field, _ in result["absent"]}
        later = {f: e for f, e in problems(again, document).items() if f not in given_up}

        # Step 3: Sort each error by what the retry did to it. A field that was asked for by name and is still
        # null is absent from the source, so it leaves the loop. Everything else may go round again.
        for field, (kind, message) in errors.items():
            lost = kind == "format" and again.get(field) is None  # the value was there, and is now gone
            if field not in later and not lost:
                result["fixed"].append((field, kind))
                print(f"[3]   {field}: fixed -> {again.get(field)}")
            elif kind == "missing" and again.get(field) is None:
                result["absent"].append((field, kind))
                later.pop(field)
                print(f"[3]   {field}: still null, so not in the source. Stop.")
            elif lost:
                later[field] = ("format", f"the last answer dropped this value: {found[field]!r}")
        found, errors = again, later

    result["record"] = found
    result["open"] += [(field, kind) for field, (kind, _) in errors.items()]
    return result


# A draft with two format mistakes, so that there is something to repair in a live run too.
DRAFT = {**PAPERS[0]["gold"], "published": "March 2024", "doi": "https://doi.org/10.5555/demo.desk"}
SCRIPT = [reply("tool_use", tool_use("t1", "record_study", PAPERS[0]["gold"])),   # retry: both formats right
          reply("tool_use", tool_use("t2", "record_study", PAPERS[1]["gold"])),   # sample size is null...
          reply("tool_use", tool_use("t3", "record_study", PAPERS[1]["gold"])),   # ...and null again on retry
          reply("tool_use", tool_use("t4", "record_study", PAPERS[2]["gold"]))]   # valid first time


def main() -> None:
    client = get_client(SCRIPT)
    results = {}
    for paper in PAPERS:
        print(f"{paper['id']}{' (starts from a broken draft)' if paper is PAPERS[0] else ''}")
        r = results[paper["id"]] = extract_checked(client, paper, DRAFT if paper is PAPERS[0] else None)

        # Step 4: Only a clean record goes on. One with an absent or open field goes to a person, who can look for
        # the full paper. That is something no retry can do.
        r["to"] = "human review" if r["absent"] or r["open"] else "accepted"
        print(f"[4]   {r['to']} after {len(r['prompts'])} retry(s)")

    # Step 5: Count by kind of error. Many fixed format errors mean "improve the schema or the prompt". Many
    # absent values mean the sources are thin, and more retries would only cost money.
    tally = Counter((kind, outcome) for r in results.values() for outcome in ("fixed", "absent", "open")
                    for _, kind in r[outcome])
    for (kind, outcome), n in sorted(tally.items()):
        meaning = {"fixed": "fixed by a retry", "absent": "not in the document", "open": "still wrong"}[outcome]
        print(f"[5] {kind}: {n} {meaning}")

    print(f"\n{'Real Claude' if LIVE else 'Scripted replies: this tests the loop. --live tests Claude'}")
    desk, light = results["desk-trial"], results["light-trial"]
    first = desk["prompts"][0]
    check("the retry holds the document, the failed extraction and the exact error",
          PAPERS[0]["text"] in first and json.dumps(DRAFT, indent=1) in first and "'March 2024' does not match" in first)
    check("both format errors were resolved by a retry", len(desk["fixed"]) == 2 and desk["to"] == "accepted")
    check("the absent sample size got one retry, then stopped", light["absent"] == [("sample_size", "missing")]
          and len(light["prompts"]) == 1)
    check("it stayed null and went to a person", light["record"]["sample_size"] is None and light["to"] == "human review")
    check("a valid record caused no retry", not results["nap-diary"]["prompts"])


if __name__ == "__main__":
    main()
