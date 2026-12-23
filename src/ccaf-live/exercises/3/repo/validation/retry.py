"""
E3.2 · Validate, retry with the error, know when to stop
Domain 4 · Prompt Engineering & Structured Output (20%)

WHAT THE EXAM TESTS
  - A useful retry carries three things: the document, the failed
    extraction and the specific validation error.
  - A retry can fix a wrong format, because the right value is in the
    document. It can't fix a value the document does not contain.
  - Tracking which kind each error was tells you what to change: the
    prompt, the schema or the source.

KEY IDEAS
  - strict: true already stops wrong types and missing keys. It also
    accepts "pattern", so a format you know can go in the tool's schema:
    a finished call then has that format (still check stop_reason
    first). The patterns are kept in code here so that you can watch the
    loop.
  - You still need the loop for rules a strict schema can't hold:
    minimum values and rules across fields.
  - Distractor: "retry until validation passes". Wrong: when the
    information is absent, each extra retry is pressure to invent it.
  - Distractor: "send the same request again". Wrong: without the exact
    error Claude can only guess what was wrong with its answer.
  - Distractor: "send only the error, to save tokens". Wrong: the API
    keeps nothing between calls, so without the document Claude can't
    look the value up.

RUN
  python -m validation.retry          scripted replies, no key needed
  python -m validation.retry --live   real Claude repairs the draft:
                                      about 4 calls
"""

from __future__ import annotations

import json
from collections import Counter

from extraction.extract import ask, extract
from validation.rules import problems

MAX_RETRIES = 2


def retry_prompt(document: str, failed: dict, errors: dict) -> str:
    # Step 2: The retry is a complete new request. Without the document Claude can't look again, without its last
    # answer it may change good fields, and without the exact error it can only guess what was wrong.
    listed = "\n".join(f"- {field}: {message}" for field, (_, message) in errors.items())
    return (f"{ask(document)}\n\nAn earlier extraction of this document failed validation.\n"
            f"<failed_extraction>\n{json.dumps(failed, indent=1)}\n</failed_extraction>\n"
            f"<validation_errors>\n{listed}\n</validation_errors>\n"
            "Fix these fields and keep the others. If the document does not state a value, return null: do not "
            "guess.")


def extract_checked(client, paper: dict, draft: dict | None = None, log=lambda line: None) -> dict:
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
            log(f"[1]   {field}: {message}")
        result["prompts"].append(retry_prompt(document, found, errors))
        log(f"[2]   retry {len(result['prompts'])}: document + last answer + {len(errors)} error(s)")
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
                log(f"[3]   {field}: fixed -> {again.get(field)}")
            elif kind == "missing" and again.get(field) is None:
                result["absent"].append((field, kind))
                later.pop(field)
                log(f"[3]   {field}: still null, so not in the source. Stop.")
            elif lost:
                later[field] = ("format", f"the last answer dropped this value: {found[field]!r}")
        found, errors = again, later

    result["record"] = found
    result["open"] += [(field, kind) for field, (kind, _) in errors.items()]
    return result


def destination(result: dict) -> str:
    # Step 4: Only a clean record goes on. One with an absent or open field goes to a person, who can look for the
    # full paper. That is something no retry can do.
    return "human review" if result["absent"] or result["open"] else "accepted"


def tally(results: list[dict]) -> Counter:
    # Step 5: Count by kind of error. Many fixed format errors mean "improve the schema or the prompt". Many absent
    # values mean the sources are thin, and more retries would only cost money.
    return Counter((kind, outcome) for r in results for outcome in ("fixed", "absent", "open")
                   for _, kind in r[outcome])


def main() -> None:
    from claude_env import LIVE, get_client
    from demo.checks import check
    from demo.retry_replies import DRAFT, SCRIPT
    from explain import explained
    from papers.library import PAPERS

    say = explained({
        1: "The tool's schema doesn't enforce these rules, so code checks them. The exact message goes into the retry.",
        2: "A retry is a whole new request. Without the paper Claude can't look again, without the error it can only guess.",
        3: "Did the retry help? A wrong format can be fixed. A value that is still null when asked for again counts as absent.",
        4: "Only a clean record is accepted. For the rest, a person can look for the full paper, which no retry can do.",
        5: "The kind tells you what to change: for many format errors the prompt or schema, for many missing values the sources.",
    })
    client, results = get_client(SCRIPT), {}
    for paper in PAPERS:
        draft = DRAFT if paper is PAPERS[0] else None
        print(f"{paper['id']}{' (starts from a broken draft)' if draft else ''}")
        r = results[paper["id"]] = extract_checked(client, paper, draft, log=say)
        say(f"[4]   {destination(r)} after {len(r['prompts'])} retry(s)")

    meaning = {"fixed": "fixed by a retry", "absent": "not in the document", "open": "still wrong"}
    for (kind, outcome), n in sorted(tally(list(results.values())).items()):
        say(f"[5] {kind}: {n} {meaning[outcome]}")

    print(f"\n{'Real Claude' if LIVE else 'Scripted replies: this tests the loop. --live tests Claude'}")
    desk, light = results["desk-trial"], results["light-trial"]
    first = desk["prompts"][0]
    carried = (PAPERS[0]["text"], json.dumps(DRAFT, indent=1), "'March 2024' does not match")
    check("the retry holds the document, the failed extraction and the exact error", all(x in first for x in carried))
    check("both format errors were resolved by a retry", len(desk["fixed"]) == 2 and destination(desk) == "accepted")
    check("the absent sample size got one retry, then stopped",
          light["absent"] == [("sample_size", "missing")] and len(light["prompts"]) == 1)
    still_null = light["record"] is not None and light["record"]["sample_size"] is None
    check("it stayed null and went to a person", still_null and destination(light) == "human review")
    check("a valid record caused no retry", not results["nap-diary"]["prompts"])


if __name__ == "__main__":
    main()
