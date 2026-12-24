"""
Sends 100 papers as one batch and resubmits only the failures by id.

  - Each round: submit, sort the results by custom_id, fix the failures.
  - A long paper is split, and its parts are merged again.
  - Every record must pass validation/rules.py, or a person gets it.

Run:
  python -m batch.pipeline                scripted, 100 papers, no key
  python -m batch.pipeline --live         a real batch of 10 papers: may
                                          take up to 24 hours
  python -m batch.pipeline --live --all   a real batch of all 100
"""

from __future__ import annotations

from types import SimpleNamespace

from batch.deadline import COLLECT_HOURS, SLA_HOURS, retry_route
from batch.failures import merge, next_step, paper_of, split
from batch.submit import build, run_batch, run_now
from extraction.extract import read_record
from validation.rules import problems

MAX_ROUNDS = 3


# We define process(): it takes all papers through up to MAX_ROUNDS rounds and returns, in a SimpleNamespace, the records, the papers left for a person, and what each round sent and lost.
def process(client, papers: list[dict], log=lambda line: None) -> SimpleNamespace:
    # We keep each paper's text under its id, the custom_id it is sent under (the braces are a short for loop that builds a dict).
    text = {p["id"]: p["text"] for p in papers}

    # parts_of starts empty; for each paper we split, it will hold the ids of its parts.
    parts_of: dict[str, list[str]] = {}

    # We make one batch request per paper with build(custom_id, document) (the brackets are a short for loop).
    todo = [build(i, t) for i, t in text.items()]

    # We start with no records, nobody in review, and no rounds in sent and failed.
    records, review, sent, failed = {}, [], [], []

    # The clock starts at COLLECT_HOURS, since a paper may wait that long for the batch to go out, and the first round goes as a batch.
    used, route = float(COLLECT_HOURS), "batch"

    # We go round at most MAX_ROUNDS times (the _ means we don't need the round number).
    for _ in range(MAX_ROUNDS):
        # We note the custom_id of every request this round sends.
        sent.append([r["custom_id"] for r in todo])

        # We send the round with run_batch() or, when route is "messages", run_now(); both return the results by custom_id and the hours it took.
        results, hours = (run_batch if route == "batch" else run_now)(client, todo, log)

        # We add the round's hours to the clock and start an empty list, again, for the requests of the next round.
        used, again = used + hours, []

        # We add an empty set for this round; it will hold the papers that failed in it.
        failed.append(set())

        # We go through this round's requests one by one.
        for request in todo:
            # We take the request's custom_id, the key its result is stored under.
            cid = request["custom_id"]

            # next_step(result, document) from batch/failures.py reads the result and says what to do with this paper.
            step = next_step(results[cid], text[cid])

            # If the paper is done, we keep its record and go on to the next request.
            if step == "done":
                # read_record(message) takes the record out of the finished tool call, and we store it under its custom_id.
                records[cid] = read_record(results[cid].message)

                # continue skips the rest of the loop for this request.
                continue

            # We print the paper's id and what happens to it.
            log(f"[3]   {cid}: {step}")

            # We add the paper to this round's failures; paper_of(custom_id) turns a part's id, like paper-007_part2, back into its paper's.
            failed[-1].add(paper_of(cid))

            #   Good practice: resubmit only the requests that failed, each changed so it can succeed (split, more max_tokens), under an id that leads back to its document.

            #   Bad practice: sending the whole batch again because a few failed: you pay twice for the ones that worked, and an unchanged failure can fail again.

            # Step 4:

            # If the paper is too long, we split it into parts.
            if step == "split":
                # split(document) cuts the text into parts; enumerate(…, 1) numbers them from 1, so each part gets its own id, like paper-007_part1 (the braces are a short for loop).
                pieces = {f"{cid}_part{n}": piece for n, piece in enumerate(split(text[cid]), 1)}

                # We add the parts' texts to text (`|=` merges one dict into another).
                text |= pieces

                # We remember which part ids belong to this paper, so merge() can put them together later.
                parts_of[cid] = list(pieces)

                # Each part gets its own request from build(custom_id, document) for the next round.
                again += [build(i, piece) for i, piece in pieces.items()]

            # A paper that next_step() gives to a person joins the review list and gets no new request.
            elif step == "review":
                review.append(cid)

            # Anything else is sent again.
            else:
                # We take the request's max_tokens, twice as much after "more room", otherwise the same.
                room = request["params"]["max_tokens"] * (2 if step == "more room" else 1)

                # build(custom_id, document, max_tokens) makes the new request, and it joins the next round.
                again.append(build(cid, text[cid], room))

        # Only these failures make the next round.
        todo = again

        # When there are none, the job is done and break leaves the loop.
        if not todo:
            break

        # retry_route(hours_left) from batch/deadline.py picks another batch or the Messages API for the next round.
        route = retry_route(SLA_HOURS - used)

        # We print how many requests go again, out of all the papers.
        log(f"[4] resubmit {len(todo)} requests, not {len(papers)}")

        # We print the hours left before the deadline (`:.1f` shows one decimal) and the route they lead to.
        log(f"[5] {SLA_HOURS - used:.1f} h left before the deadline -> {route}")

    # The requests still failing after the last round go to a person.
    review += [r["custom_id"] for r in todo]

    # We go through the split papers from the last one back (reversed), so a part that was split again is put together first.
    for paper_id, ids in reversed(parts_of.items()):
        # We take each part's record out of records with pop(), for the parts that have one (the brackets are a short for loop).
        parts = [records.pop(i) for i in ids if i in records]

        # If every part has a record, merge(parts) makes them one record for the whole paper.
        if len(parts) == len(ids):
            records[paper_id] = merge(parts)

        # Otherwise the parts leave the review list and the whole paper goes to a person instead.
        else:
            review = [i for i in review if i not in ids] + [paper_id]

    # A strict schema only holds the shape, so every whole record must also pass problems(record, document) from validation/rules.py; we go through the ones that break a rule.
    for cid in [i for i, record in records.items() if problems(record, text[i])]:
        # We print that this record breaks a rule and goes to review.
        log(f"    {cid}: breaks a rule -> review")

        # We take it out of the records (del removes a key from a dict).
        del records[cid]

        # We append its id to review, so a person gets it.
        review.append(cid)

    # We return everything in one SimpleNamespace: records, review, the ids sent and failed in each round, and the hours used.
    return SimpleNamespace(records=records, review=review, sent=sent, failed=failed, hours=used)


def main() -> None:
    import re
    import sys

    from batch.deadline import BATCH_LIMIT, MAX_WINDOW, WORST_CASE
    from claude_env import LIVE, get_client
    from demo.batch_replies import ScriptedBatches
    from demo.checks import check
    from explain import explained
    from papers.corpus import OVERSIZED, make_corpus

    say = explained({
        1: "Each request has its paper's id as custom_id. Test one first: a batch reports a bad request only after it has ended.",
        2: "The results come in any order, so each one is stored under its custom_id, never by its position in the list.",
        3: "The same request again helps after a server error. A long paper must be split. An unfinished answer needs more room.",
        4: "Only the failures go again: papers that worked are not paid for twice. Each part of a split paper gets its own id.",
        5: "A second batch can take 24 hours too. If less time is left, the failures go through the Messages API at full price.",
    })
    papers = make_corpus(100 if not LIVE or "--all" in sys.argv else 10)
    client = get_client([])
    if not LIVE:
        client.messages.batches = ScriptedBatches(papers)
    done = process(client, papers, log=say)

    say(f"[5] this run: {done.hours:.1f} h of {SLA_HOURS} h, with {COLLECT_HOURS} h of waiting"
        f"{'' if LIVE else ' (simulated clock)'}")
    say(f"[5] submit at least every {SLA_HOURS} - {BATCH_LIMIT} = {MAX_WINDOW} h. Here it is every {COLLECT_HOURS} h")
    say(f"[5] worst case: {COLLECT_HOURS} + {BATCH_LIMIT} = {WORST_CASE} h, so {SLA_HOURS - WORST_CASE} h stay for "
        f"retries -> {retry_route(SLA_HOURS - WORST_CASE)}")

    print()
    first, ids = done.sent[0], [p["id"] for p in papers]
    check(f"{len(papers)} papers sent in one batch, each with a valid custom_id of its own",
          first == ids and len(set(ids)) == len(ids) and all(re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", i) for i in ids))
    check("every result is stored under the right paper",
          all(done.records[p["id"]]["title"] == p["gold"]["title"] for p in papers if p["id"] in done.records))
    check("later rounds held failures only",
          all({paper_of(i) for i in ids_sent} <= bad for ids_sent, bad in zip(done.sent[1:], done.failed)))
    check("every paper ended with a record or in review", sorted([*done.records, *done.review]) == ids)
    if not LIVE:
        whole = [done.records[papers[i]["id"]] == papers[i]["gold"] for i in OVERSIZED]
        check("both oversized papers are whole again, funder from the last part included", all(whole))
    expired = SimpleNamespace(type="expired")
    check("an expired request is sent again unchanged", next_step(expired, "text") == "same again")
    check(f"the worst case fits the {SLA_HOURS} h SLA",
          WORST_CASE < SLA_HOURS and retry_route(SLA_HOURS - WORST_CASE) == "messages")
    check("this run met the SLA", done.hours <= SLA_HOURS)


if __name__ == "__main__":
    main()
