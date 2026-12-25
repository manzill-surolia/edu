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

# A paper's id -> the ids of its parts: "paper-007" -> ["paper-007_part1", ...].
PartsOf = dict[str, list[str]]


# process(): takes all papers through up to MAX_ROUNDS rounds of batches.
#   def process(...)       makes a function with this name; main() runs it
#   client                 the connection to the model
#   papers: list[dict]     input: the papers, each with its "id", like
#                          "paper-007", and its "text"
#   log=lambda line: None  where the log goes; by default nowhere
#   -> SimpleNamespace     returns the records, the papers left for a
#                          person, what each round sent and lost, and
#                          the hours used
def process(client, papers: list[dict], log=lambda line: None) -> SimpleNamespace:
    # We keep each paper's text under its id, the custom_id it is sent under (the braces are a short for loop that builds a dict).
    #   {...: ... for p in papers}  a dict with one key per paper
    #   p["id"]                     the key: the paper's id, "paper-007"
    #   p["text"]                   the value: the paper's text
    text = {p["id"]: p["text"] for p in papers}

    # parts_of starts empty; for each paper we split, it will hold the ids of its parts.
    parts_of: PartsOf = {}

    # We make one batch request per paper with build(custom_id, document) (the brackets are a short for loop).
    #   [... for i, t in ...]  a list with one request per paper
    #   text.items()           each paper's id (i) with its text (t)
    #   build(i, t)            the request for that paper
    todo = [build(i, t) for i, t in text.items()]

    # We start with no records: the dict will hold each finished record under its custom_id.
    records = {}

    # We start with nobody in review: the list will hold the ids that a person gets.
    review = []

    # We start with no rounds in sent: each round will add the ids it sends.
    sent = []

    # We start with no rounds in failed: each round will add the papers that failed in it.
    failed = []

    # The clock starts at COLLECT_HOURS, since a paper may wait that long for the batch to go out.
    used = float(COLLECT_HOURS)

    # The first round goes as a batch, at half price.
    route = "batch"

    # We go round at most MAX_ROUNDS times (the _ means we don't need the round number).
    for _ in range(MAX_ROUNDS):
        # We note the custom_id of every request this round sends (the brackets are a short for loop).
        #   [... for r in todo]  a list with one item per request
        #   r["custom_id"]       the request's id, "paper-007"
        sent.append([r["custom_id"] for r in todo])

        # If route is "batch", this round goes out with run_batch(), as one batch at half price.
        if route == "batch":
            send_round = run_batch
        else:
            # If not, it goes out with run_now(), through the Messages API, because the deadline is too close for a batch.
            send_round = run_now

        # We send the round; both functions return the results by custom_id and the hours it took (two names filled at once).
        #   send_round(client, todo, log)  run_batch() or run_now() on todo
        #   results, hours = ...           fills two names from the pair
        results, hours = send_round(client, todo, log)

        # We add the round's hours to the clock.
        used = used + hours

        # We start an empty list, again, for the requests of the next round.
        again = []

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
                # split(document) cuts the paper's text into parts under MAX_CHARS, each starting with the title line.
                paper_parts = split(text[cid])

                # We give each part its own id, like paper-007_part1, so its result leads back to its paper (the braces are a short for loop).
                #   enumerate(paper_parts, 1)  each part, numbered from 1
                #   f"{cid}_part{n}"           the key: the part's id
                #   piece                      the value: the part's text
                pieces = {f"{cid}_part{n}": piece for n, piece in enumerate(paper_parts, 1)}

                # We add the parts' texts to text (`|=` merges one dict into another).
                text |= pieces

                # We remember which part ids belong to this paper, so merge() can put them together later.
                parts_of[cid] = list(pieces)

                # Each part gets its own request from build(custom_id, document) for the next round.
                #   [... for i, piece in ...]  one request per part
                #   pieces.items()             each part's id with its text
                #   again += ...               adds them at the end of again
                again += [build(i, piece) for i, piece in pieces.items()]

            # A paper that next_step() gives to a person joins the review list and gets no new request.
            elif step == "review":
                review.append(cid)

            # Anything else is sent again.
            else:
                # We take the params of the request this round sent.
                params = request["params"]

                # We start from the same max_tokens as before.
                room = params["max_tokens"]

                # If the reply was cut off ("more room"), we double max_tokens; the same limit would cut it off again.
                if step == "more room":
                    room = room * 2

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

    # The requests still failing after the last round go to a person (the brackets are a short for loop).
    #   [... for r in todo]  one id per request still failing
    #   review += ...        adds them at the end of review
    review += [r["custom_id"] for r in todo]

    # We go through the split papers from the last one back (reversed), so a part that was split again is put together first.
    #   parts_of.items()      each paper's id with its part ids
    #   reversed(...)         the same pairs, the last one first
    #   for paper_id, ids in  fills two names from each pair
    for paper_id, ids in reversed(parts_of.items()):
        # We start an empty list for the records of this paper's parts.
        parts = []

        # We go through the paper's part ids in their order.
        for part_id in ids:
            # A part without a record failed, so it has nothing to give, and continue goes on to the next part.
            if part_id not in records:
                continue

            # We take the part's record out of records with pop(), as it will be part of the whole paper's record.
            part_record = records.pop(part_id)

            # We add it to parts.
            parts.append(part_record)

        # If every part has a record, the paper can be put together again.
        if len(parts) == len(ids):
            # merge(parts) makes the parts' records one record, and we store it under the whole paper's id.
            records[paper_id] = merge(parts)

            # continue goes on to the next paper: this one needs no review.
            continue

        # We start an empty list for the review ids we keep.
        kept = []

        # We go through the review list in its order.
        for review_id in review:
            # A part of this paper leaves the review list, because the whole paper goes there instead; any other id stays.
            if review_id not in ids:
                kept.append(review_id)

        # The review list is the ids we kept, then the whole paper, so a person gets the paper in one piece.
        review = kept + [paper_id]

    # We start an empty list for the records that break a rule: a strict schema only holds the shape, so each record must also pass problems() from validation/rules.py.
    broken = []

    # We go through the records with their ids, in their order.
    for record_id, record in records.items():
        # If problems() finds a rule the record breaks, we add its id to broken.
        if problems(record, text[record_id]):
            broken.append(record_id)

    # We go through the records that break a rule.
    for cid in broken:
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
