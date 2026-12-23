"""
E3.4 · 100 papers in a batch, failures resubmitted by id
Domain 4 · Prompt Engineering & Structured Output (20%)

WHAT THE EXAM TESTS
  - The Message Batches API costs half as much and ends within 24 hours,
    with no promise of being faster. Use it when nobody is waiting.
  - Results come back in any order. custom_id is what ties a result to
    its document.
  - Resubmit only the failures, and change what made them fail: split a
    document that was too long.
  - The SLA sets how often you submit: 30 hours - 24 for the batch = at
    most 6 hours apart. Every 4 hours leaves 2 for retries.
  - Nobody can run YOUR tools in the middle of a batch request, so a
    tool loop needs a later request. (Anthropic's server tools do run
    inside one.) That is fine here: the tool call is the answer.

KEY IDEAS
  - Get the prompt right on a few papers first, as E3.3 does. A paper
    that works the first time is one you don't pay for twice.
  - Distractor: "most batches end within an hour, so promise the results
    in two". Wrong: that is the usual time, not a limit. Only 24 hours
    is safe in an SLA.
  - Distractor: "some requests failed, so submit the whole batch again".
    Wrong: you pay again for every paper that already worked.
  - Distractor: "send a document that was too long once more,
    unchanged". Wrong: it fails the same way every time. Expired and
    server errors do go again as they are.

RUN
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

            # Step 4: Build the next round from the failures only. A part gets its own custom_id made from the
            # paper's id, so its result can find its way back.
            if step == "split":
                pieces = {f"{cid}_part{n}": piece for n, piece in enumerate(split(text[cid]), 1)}
                text |= pieces
                parts_of[cid] = list(pieces)
                again += [build(i, piece) for i, piece in pieces.items()]
            elif step == "review":
                review.append(cid)
            else:
                room = request["params"]["max_tokens"] * (2 if step == "more room" else 1)
                again.append(build(cid, text[cid], room))
        todo = again
        if not todo:
            break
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

    # A strict schema only holds the shape, so every whole record must also pass the rules of E3.2. What breaks one goes
    # to a person. In a large job, let validation/retry.py try first: a retry can fix a wrong format.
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
