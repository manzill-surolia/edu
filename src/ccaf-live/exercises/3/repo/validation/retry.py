"""
Checks each record, retries with the exact error, and stops in time.

  - A broken rule sends the paper, the last answer and the error again.
  - A value still null when asked for by name is absent: it stops there.
  - What is left goes to a person.

Run:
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


#   Good practice: put the document, Claude's failed answer and the exact error message in a retry, because each request is new and Claude remembers nothing of the last one.

#   Bad practice: a retry that only says "try again": Claude can't look at the document again, may change fields that were right, and can only guess what was wrong.

def retry_prompt(document: str, failed: dict, errors: dict) -> str:
    # Step 2:

    listed = "\n".join(f"- {field}: {message}" for field, (_, message) in errors.items())
    # ask(document) puts the paper first; then come the failed extraction as JSON, the errors, and what to do about them.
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

        #   Good practice: sort each failed check into a format slip a retry can fix or a fact missing from the source, and stop retrying the missing ones.

        #   Bad practice: asking again and again for a value the document never states: Claude can only return null or invent one, and each retry costs a call.

        # Step 3:

        for field, (kind, message) in errors.items():
            # A format error whose value came back null was not fixed: the value was there, and is now gone.
            lost = kind == "format" and again.get(field) is None
            # An error the retry no longer breaks is fixed, unless it was "fixed" by dropping the value.
            if field not in later and not lost:
                result["fixed"].append((field, kind))
                log(f"[3]   {field}: fixed -> {again.get(field)}")
            # A missing value still null after being asked for by name is not in the source: it is absent and leaves the loop.
            elif kind == "missing" and again.get(field) is None:
                result["absent"].append((field, kind))
                later.pop(field)
                log(f"[3]   {field}: still null, so not in the source. Stop.")
            # A lost value goes round again, with an error that shows the value it had.
            elif lost:
                later[field] = ("format", f"the last answer dropped this value: {found[field]!r}")
        # The retry's answer and the errors left are what the next round works on, up to MAX_RETRIES retries.
        found, errors = again, later

    result["record"] = found
    result["open"] += [(field, kind) for field, (kind, _) in errors.items()]
    return result


#   Good practice: send a record to a person when the missing fact lies outside the document you gave Claude; a person can find the full source, Claude cannot.

#   Bad practice: retrying until the record passes: pressed for a fact that is not in the text, Claude may make one up just to satisfy the rule.

def destination(result: dict) -> str:
    # Step 4:

    return "human review" if result["absent"] or result["open"] else "accepted"


#   Good practice: count which kinds of errors your retries fix; many format fixes mean the prompt or schema should state the format more clearly up front.

#   Bad practice: leaving retries to fix the same format slip in every document: each fix costs a second call that a clearer schema or prompt would save.

def tally(results: list[dict]) -> Counter:
    # Step 5:

    counts = Counter()
    for r in results:
        for outcome in ("fixed", "absent", "open"):
            # Each list holds (field, kind) pairs, as extract_checked() filled them; each pair adds 1 to its (kind, outcome) count.
            for _, kind in r[outcome]:
                counts[(kind, outcome)] += 1
    return counts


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
