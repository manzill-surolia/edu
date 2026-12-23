"""
E3.4 · 100 papers in one batch, with failures resubmitted by custom_id
Exercise 3 · Build a Structured Data Extraction Pipeline

WHAT THE EXAM TESTS
  - The Message Batches API costs half as much and ends within 24 hours, with no promise of being faster. Use it
    when nobody is waiting.
  - Results come back in any order. custom_id is what ties a result to its document.
  - Resubmit only the failures, and change what made them fail: split a document that was too long.
  - Plan for the worst case: the time a paper waits for the next batch + 24 hours + the time for retries.

EXAM TRAP
  Planning with the usual time (most batches end within an hour). Only the 24-hour limit is safe in an SLA, and
  what isn't done by then comes back as "expired", not finished.

RUN
  python step4_batch.py                scripted batch of 100 papers, no key needed
  python step4_batch.py --live         a real batch of the first 10 papers (it may take up to 24 hours)
  python step4_batch.py --live --all   a real batch of all 100
"""

from __future__ import annotations

import re
import sys
import time
from collections import Counter
from datetime import datetime, timedelta
from types import SimpleNamespace

from claude_env import LIVE, get_client, reply, tool_use
from corpus import OVERSIZED, make_corpus
from step1_extract import ask, check, not_in_source, read_record, request_for

SLA_HOURS = 30       # a paper that arrives now must be in the database within this time
COLLECT_HOURS = 4    # a new batch goes out this often, so a paper waits up to this long first
BATCH_LIMIT = 24     # a batch ends within 24 hours; unfinished requests expire
MAX_CHARS = 12_000   # a rejected paper longer than this is split. Set low for the demo: real Claude takes these whole
MAX_ROUNDS = 3


def build(custom_id: str, document: str, max_tokens: int = 16000) -> dict:
    # Step 1: One request per paper, with the paper's own id as custom_id. The params are the same request step 1
    # of this exercise sends, so test one there first: a batch reports a bad request only after it has ended.
    return {"custom_id": custom_id, "params": request_for(ask(document), max_tokens=max_tokens)}


def split(document: str) -> list[str]:
    """Cut at line ends into parts under MAX_CHARS. Each part starts with the title line, so Claude knows the paper."""
    title, *lines = document.splitlines()
    parts, part = [], title
    for line in lines:
        if len(part) + len(line) >= MAX_CHARS:
            parts.append(part)
            part = title
        part += "\n" + line
    return parts + [part]


def next_step(result, document: str) -> str:
    # Step 3: Each outcome needs its own answer. Expired and server errors were not the paper's fault, so the same
    # request goes again. An invalid request fails every time unless it changes. The rest is for a person.
    if result.type == "succeeded":
        if read_record(result.message) is not None:
            return "done"
        if result.message.stop_reason == "model_context_window_exceeded":  # it fitted, but left no room to answer
            return "split" if len(document) > MAX_CHARS else "review"
        return {"max_tokens": "more room", "refusal": "review"}.get(result.message.stop_reason, "same again")
    if result.type == "errored" and result.error.error.type == "invalid_request_error":
        return "split" if len(document) > MAX_CHARS else "review"
    return "review" if result.type == "canceled" else "same again"


def paper_of(custom_id: str) -> str:
    """paper-007_part2 belongs to paper-007."""
    return custom_id.split("_part")[0]


def merge(parts: list[dict]) -> dict:
    """One record from the parts of a paper: the first part that states a value wins, and citations are added up."""
    whole = dict(parts[0])
    for part in parts[1:]:
        whole |= {f: v for f, v in part.items() if whole[f] is None and v is not None}
        whole["cited_works"] = whole["cited_works"] + [w for w in part["cited_works"] if w not in whole["cited_works"]]
    return whole


def run_batch(client, requests: list[dict]) -> tuple[dict, float]:
    """Submit, wait for "ended", and return {custom_id: result} and the hours it took."""
    batch = client.messages.batches.create(requests=requests)
    print(f"[1] {batch.id}: {len(requests)} requests submitted{', checking once a minute' if LIVE else ''}")
    while (batch := client.messages.batches.retrieve(batch.id)).processing_status != "ended":
        time.sleep(60)

    # Step 2: Store results under their custom_id. The order of the results says nothing about the order sent.
    entries = list(client.messages.batches.results(batch.id))
    results = {entry.custom_id: entry.result for entry in entries}
    hours = (batch.ended_at - batch.created_at).total_seconds() / 3600
    print(f"[2] ended after {hours:.1f} h; first result: {entries[0].custom_id}")
    print("    " + ", ".join(f"{n} {kind}" for kind, n in sorted(Counter(r.type for r in results.values()).items())))
    return results, hours


def run_now(client, requests: list[dict]) -> tuple[dict, float]:
    """The same requests through the Messages API: full price, but minutes instead of up to 24 hours."""
    results, start = {}, time.monotonic()
    for r in requests:
        try:
            # Streamed, because the SDK refuses a large max_tokens without it (it could take over 10 minutes).
            with client.messages.stream(**r["params"]) as stream:
                results[r["custom_id"]] = SimpleNamespace(type="succeeded", message=stream.get_final_message())
        except Exception as exc:  # noqa: BLE001 - any API error becomes a result, as it does in a batch
            error = SimpleNamespace(type=getattr(exc, "type", None) or "api_error")
            results[r["custom_id"]] = SimpleNamespace(type="errored", error=SimpleNamespace(error=error))
    return results, (time.monotonic() - start) / 3600


def retry_route(hours_left: float) -> str:
    # Step 5: A second batch can take 24 hours again. If less than that is left before the deadline, the failures
    # go through the Messages API. They are few, so the full price hardly matters.
    return "batch" if hours_left >= BATCH_LIMIT else "messages"


def process(client, papers: list[dict]) -> SimpleNamespace:
    text = {p["id"]: p["text"] for p in papers}  # custom_id -> the document text sent under that id
    parts_of: dict[str, list[str]] = {}          # a split paper -> the ids of its parts
    todo = [build(i, t) for i, t in text.items()]
    records, review, sent, failed = {}, [], [], []
    used, route = float(COLLECT_HOURS), "batch"
    for _ in range(MAX_ROUNDS):
        sent.append([r["custom_id"] for r in todo])
        results, hours = (run_batch if route == "batch" else run_now)(client, todo)
        used, again = used + hours, []
        failed.append(set())
        for request in todo:
            cid = request["custom_id"]
            step = next_step(results[cid], text[cid])
            if step == "done":
                records[cid] = read_record(results[cid].message)
                continue
            print(f"[3]   {cid}: {step}")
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
        print(f"[4] resubmit {len(todo)} requests, not {len(papers)}")
        print(f"[5] {SLA_HOURS - used:.1f} h left before the deadline -> {route}")

    review += [r["custom_id"] for r in todo]  # still failing after the last round
    for paper_id, ids in parts_of.items():
        parts = [records.pop(i) for i in ids if i in records]
        if len(parts) == len(ids):
            records[paper_id] = merge(parts)
        else:
            review = [i for i in review if i not in ids] + [paper_id]
    return SimpleNamespace(records=records, review=review, sent=sent, failed=failed, hours=used)


# ---------------------------------------------------------------------------
# The offline stand-in for client.messages.batches, with a simulated clock.
# ---------------------------------------------------------------------------
class ScriptedBatches:
    def __init__(self, papers: list[dict]):
        self.gold = {p["id"]: p["gold"] for p in papers}
        self.batches: list[list[dict]] = []

    def create(self, requests):
        self.batches.append(list(requests))
        return SimpleNamespace(id=f"scripted_batch_{len(self.batches)}")

    def retrieve(self, batch_id):
        start = datetime(2026, 12, 1, 9, 0)
        took = timedelta(minutes=54 if batch_id.endswith("_1") else 18)
        return SimpleNamespace(id=batch_id, processing_status="ended", created_at=start, ended_at=start + took)

    def results(self, batch_id):
        n = int(batch_id.rsplit("_", 1)[1])
        for r in reversed(self.batches[n - 1]):  # another order than they were sent in
            yield SimpleNamespace(custom_id=r["custom_id"], result=self.answer(n, r["custom_id"], r["params"]))

    def answer(self, round_no: int, cid: str, params: dict):
        document = params["messages"][0]["content"]
        if len(document) > MAX_CHARS + 500:  # as if this were over the model's context window
            return self.error("invalid_request_error")
        if round_no == 1 and cid in ("paper-021", "paper-064"):
            return self.error("api_error")
        if round_no == 1 and cid == "paper-033":
            return SimpleNamespace(type="succeeded", message=reply("max_tokens"))
        found = dict(self.gold[paper_of(cid)])
        for field in not_in_source(found, document):  # a part only yields what that part says
            found[field] = [] if field == "cited_works" else None
        return SimpleNamespace(type="succeeded", message=reply("tool_use", tool_use("t", "record_study", found)))

    @staticmethod
    def error(kind: str):
        return SimpleNamespace(type="errored", error=SimpleNamespace(error=SimpleNamespace(type=kind)))


def main() -> None:
    papers = make_corpus(100 if not LIVE or "--all" in sys.argv else 10)
    client = get_client([])
    if not LIVE:
        client.messages.batches = ScriptedBatches(papers)
    done = process(client, papers)

    worst = COLLECT_HOURS + BATCH_LIMIT
    print(f"[5] this run: {done.hours:.1f} h of {SLA_HOURS} h, with {COLLECT_HOURS} h of waiting"
          f"{'' if LIVE else ' (simulated clock)'}")
    print(f"[5] worst case: {COLLECT_HOURS} + {BATCH_LIMIT} = {worst} h, so {SLA_HOURS - worst} h stay for retries -> "
          f"{retry_route(SLA_HOURS - worst)}")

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
    check(f"the worst case fits the {SLA_HOURS} h SLA", worst < SLA_HOURS and retry_route(SLA_HOURS - worst) == "messages")
    check("this run met the SLA", done.hours <= SLA_HOURS)


if __name__ == "__main__":
    main()
