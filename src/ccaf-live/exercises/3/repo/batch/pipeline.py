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


def process(client, papers: list[dict], log=lambda line: None) -> SimpleNamespace:
    """All papers through up to MAX_ROUNDS rounds. Returns the records, and the papers left for a person."""
    text = {p["id"]: p["text"] for p in papers}  # custom_id -> the document text sent under that id
    parts_of: dict[str, list[str]] = {}          # a split paper -> the ids of its parts
    todo = [build(i, t) for i, t in text.items()]
    records, review, sent, failed = {}, [], [], []
    used, route = float(COLLECT_HOURS), "batch"
    for _ in range(MAX_ROUNDS):
        sent.append([r["custom_id"] for r in todo])
        results, hours = (run_batch if route == "batch" else run_now)(client, todo, log)
        used, again = used + hours, []
        failed.append(set())
        for request in todo:
            cid = request["custom_id"]
            step = next_step(results[cid], text[cid])
            if step == "done":
                records[cid] = read_record(results[cid].message)
                continue
            log(f"[3]   {cid}: {step}")
            failed[-1].add(paper_of(cid))

            # Step 4: Resubmit failed documents with modifications (e.g., chunking oversized documents), and only those.
            #
            #   Sending all 100 papers again because 5 failed would pay twice for the 95 that worked. And a failure sent back unchanged can fail again: paper-007 is longer than MAX_CHARS, so it is cut into parts that each fit, and each part gets an id made from the paper's (paper-007_part1), so its result finds its way back to be merged.
            #
            #   Good practice: resubmit only the requests that failed, each changed so it can succeed (split, more max_tokens), under an id that leads back to its document.
            #   Bad practice: sending the whole batch again because a few failed: you pay twice for the ones that worked, and an unchanged failure can fail again.
            #
            #   So the next round is built from the failures only, each changed the way next_step() said, and its route is chosen from the hours left: this runs inside process(client, papers, log).
            # split(document) cuts a long paper into parts; each gets its own custom_id, and parts_of remembers them for merge(parts).
            if step == "split":
                pieces = {f"{cid}_part{n}": piece for n, piece in enumerate(split(text[cid]), 1)}
                text |= pieces
                parts_of[cid] = list(pieces)
                again += [build(i, piece) for i, piece in pieces.items()]
            elif step == "review":
                # A paper that next_step() gives to a person gets no new request.
                review.append(cid)
            else:
                # build(custom_id, document, max_tokens) again: twice the max_tokens after "more room", otherwise unchanged.
                room = request["params"]["max_tokens"] * (2 if step == "more room" else 1)
                again.append(build(cid, text[cid], room))
        # Only these failures make the next round; when there are none, the job is done.
        todo = again
        if not todo:
            break
        # retry_route(hours_left) from batch/deadline.py picks another batch or the Messages API for that round.
        route = retry_route(SLA_HOURS - used)
        log(f"[4] resubmit {len(todo)} requests, not {len(papers)}")
        log(f"[5] {SLA_HOURS - used:.1f} h left before the deadline -> {route}")

    review += [r["custom_id"] for r in todo]  # still failing after the last round
    for paper_id, ids in reversed(parts_of.items()):  # a part that was split again is put together first
        parts = [records.pop(i) for i in ids if i in records]
        if len(parts) == len(ids):
            records[paper_id] = merge(parts)
        else:
            review = [i for i in review if i not in ids] + [paper_id]

    # A strict schema only holds the shape, so every whole record must also
    # pass the rules of validation/rules.py. What breaks one goes to a person.
    # In a large job, let validation/retry.py try first: it can fix a format.
    for cid in [i for i, record in records.items() if problems(record, text[i])]:
        log(f"    {cid}: breaks a rule -> review")
        del records[cid]
        review.append(cid)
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
