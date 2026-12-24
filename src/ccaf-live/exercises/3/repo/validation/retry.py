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


#   Good practice: put the document, the model's failed answer and the exact error message in a retry, because each request is new and the model remembers nothing of the last one.

#   Bad practice: a retry that only says "try again": the model can't look at the document again, may change fields that were right, and can only guess what was wrong.

# We define retry_prompt(): it writes the message for a retry, as text (-> str): the paper (document), the failed record (failed) and the exact errors.
def retry_prompt(document: str, failed: dict, errors: dict) -> str:
    # Step 2:

    # For each error, an f-string writes one line with the field and its message (the _ skips the error's kind); "\n".join puts the lines one under another.
    listed = "\n".join(f"- {field}: {message}" for field, (_, message) in errors.items())

    # ask(document) puts the paper first; then come the failed extraction as JSON (json.dumps), the errors in <validation_errors>, and what to do about them.
    return (f"{ask(document)}\n\nAn earlier extraction of this document failed validation.\n"
            f"<failed_extraction>\n{json.dumps(failed, indent=1)}\n</failed_extraction>\n"
            f"<validation_errors>\n{listed}\n</validation_errors>\n"
            "Fix these fields and keep the others. If the document does not state a value, return null: do not "
            "guess.")


# We define extract_checked(): it extracts one paper, checks the record, and retries with the exact errors; it returns the record, what happened to each error, and the prompts sent (-> dict).
def extract_checked(client, paper: dict, draft: dict | None = None, log=lambda line: None) -> dict:
    # We take the paper's text.
    document = paper["text"]

    # We start from the draft if one is given (`or` takes the first that is not empty); otherwise extract(client, content) asks the model for a record.
    found = draft or extract(client, ask(document))

    # result holds the record, the errors fixed, the ones absent from the paper, the ones still open, and the retry prompts sent.
    result = {"record": found, "fixed": [], "absent": [], "open": [], "prompts": []}

    # If no record came back, there is nothing to check.
    if found is None:
        # We note the missing record as an open error.
        result["open"].append(("record", "none"))

        # We return the result at once.
        return result

    # problems(found, document) from validation/rules.py lists every rule the record breaks, as {field: (kind, message)}.
    errors = problems(found, document)

    # We retry while there are errors and fewer than MAX_RETRIES retries have been sent.
    while errors and len(result["prompts"]) < MAX_RETRIES:
        # We print each error's field and message.
        for field, (kind, message) in errors.items():
            log(f"[1]   {field}: {message}")

        # retry_prompt(document, failed, errors) writes the retry, and we append it to the prompts.
        result["prompts"].append(retry_prompt(document, found, errors))

        # We print the retry's number and how many errors it carries.
        log(f"[2]   retry {len(result['prompts'])}: document + last answer + {len(errors)} error(s)")

        # extract(client, content) sends the newest prompt ([-1] is the last in the list) as a whole new request.
        again = extract(client, result["prompts"][-1])

        # If the retry brings no record, break stops retrying.
        if again is None:
            break

        # We collect the fields already found absent from the paper in given_up (the braces make a set in a short for loop).
        given_up = {field for field, _ in result["absent"]}

        # We check the retry's record with problems() again, and keep the errors on fields not given up (the braces are a short for loop that builds a dict).
        later = {f: e for f, e in problems(again, document).items() if f not in given_up}

        #   Good practice: sort each failed check into a format slip a retry can fix or a fact missing from the source, and stop retrying the missing ones.

        #   Bad practice: asking again and again for a value the document never states: the model can only return null or invent one, and each retry costs a call.

        # Step 3:

        # We go through the errors the retry was asked to fix.
        for field, (kind, message) in errors.items():
            # A format error whose value came back null was not fixed: the value was there, and is now gone (get() gives None for a missing field).
            lost = kind == "format" and again.get(field) is None

            # An error the retry no longer breaks is fixed, unless it was "fixed" by dropping the value.
            if field not in later and not lost:
                # We append the field and its kind to the fixed list.
                result["fixed"].append((field, kind))

                # We print the field and its new value.
                log(f"[3]   {field}: fixed -> {again.get(field)}")

            # A missing value still null after being asked for by name is not in the source: it is absent, and no retry asks for it again.
            elif kind == "missing" and again.get(field) is None:
                # We append the field and its kind to the absent list.
                result["absent"].append((field, kind))

                # pop() takes the field out of later, the errors the next retry carries.
                later.pop(field)

                # We print that the field stays null and we stop asking for it.
                log(f"[3]   {field}: still null, so not in the source. Stop.")

            # A lost value goes round again, with an error that shows the value it had (`!r` prints a value the way Python writes it).
            elif lost:
                later[field] = ("format", f"the last answer dropped this value: {found[field]!r}")

        # The retry's answer and the errors left are what the next round works on, up to MAX_RETRIES retries.
        found, errors = again, later

    # The last record is the one we keep.
    result["record"] = found

    # The errors still left after the last retry are open (the brackets are a short for loop).
    result["open"] += [(field, kind) for field, (kind, _) in errors.items()]

    # We return the whole result.
    return result


#   Good practice: send a record to a person when the missing fact lies outside the document you gave the model; a person can find the full source, the model cannot.

#   Bad practice: retrying until the record passes: pressed for a fact that is not in the text, the model may make one up just to satisfy the rule.

# We define destination(): it says where a checked record goes, as text (-> str): "human review" or "accepted".
def destination(result: dict) -> str:
    # Step 4:

    # A record with a field absent from the paper or an error still open goes to a person; only a clean one is accepted (`a if … else b` picks one).
    return "human review" if result["absent"] or result["open"] else "accepted"


#   Good practice: count which kinds of errors your retries fix; many format fixes mean the prompt or schema should state the format more clearly up front.

#   Bad practice: leaving retries to fix the same format slip in every document: each fix costs a second call that a clearer schema or prompt would save.

# We define tally(): it counts, over all results, how often each kind of error ended fixed, absent or open, in a Counter.
def tally(results: list[dict]) -> Counter:
    # Step 5:

    # A Counter is a dict that starts every count at 0.
    counts = Counter()

    # We go through the result of every paper.
    for r in results:
        # We look at the three lists, one outcome after another.
        for outcome in ("fixed", "absent", "open"):
            # Each list holds (field, kind) pairs, as extract_checked() filled them; each pair adds 1 to its (kind, outcome) count.
            for _, kind in r[outcome]:
                counts[(kind, outcome)] += 1

    # We return the counts.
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
