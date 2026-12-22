"""
Topic 5.7 · Batch API — 50% cost savings, 24-hour window, and workload design
Domain 5 · Context Management & Reliability (15%)

WHAT THE EXAM TESTS
  - The Message Batches API processes Messages requests asynchronously at 50% of the standard price.
  - The processing window: most batches finish within an hour, but a batch can take up to 24 hours. Requests not
    done by then expire. Results stay available for 29 days.
  - Limits: up to 100,000 requests or 256 MB per batch.
  - Results come back in ANY order. Match them by custom_id, never by position.
  - Workload fit: use it for anything nobody is waiting on, such as nightly classification, evals (3.11), bulk
    extraction or backfills. Never use it for interactive chat or a blocking step in an agent loop.

KEY IDEAS
  - Each result has a type: succeeded, errored, canceled or expired. Retry only the failures, using a new batch
    built from their custom_ids.
  - Batch and prompt caching stack. A shared, cached system prompt across thousands of batch requests is cheaper
    still, although cache hits in a batch are best-effort.
  - A batch request can't stream (and can't use a few interactive-only options such as fast mode). Each request
    is otherwise an ordinary Messages request: tools, structured outputs and images all work.
  - Distractor: "batch because it is faster". No. It is cheaper, not faster.
  - Distractor: "results[i] answers requests[i]". No. The order is not guaranteed.

RUN
  python 05_batch_api.py          offline: builds requests, cost comparison, result merge with scripted results
  python 05_batch_api.py --live   submits a small batch and polls until it ends
"""

from __future__ import annotations

import os
import sys
import time

MODEL = os.environ.get("CLAUDE_MODEL", "claude-opus-5-6")

TICKETS = {
    "t-001": "My parcel arrived with a cracked screen.",
    "t-002": "How do I change the email on my account?",
    "t-003": "I was charged twice for order 5512.",
    "t-004": "Do you ship to Iceland?",
}
CATEGORIES = ["damage", "account", "billing", "shipping", "other"]

# ---------------------------------------------------------------------------
# One request per item. custom_id is YOUR key: make it the business id (the
# ticket id), so a result can be joined back without any lookup table. The
# params are an ordinary Messages request. Here, structured outputs constrain
# the answer to one of the allowed categories.
# ---------------------------------------------------------------------------
SCHEMA = {
    "type": "object",
    "properties": {"category": {"type": "string", "enum": CATEGORIES}},
    "required": ["category"],
    "additionalProperties": False,
}
SYSTEM = "Classify the customer support ticket into exactly one category."


def build_requests(tickets: dict[str, str]) -> list[dict]:
    return [
        {
            "custom_id": ticket_id,
            "params": {
                "model": MODEL,
                "max_tokens": 1000,
                "output_config": {"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
                "system": SYSTEM,  # identical on every request: a cache candidate
                "messages": [{"role": "user", "content": text}],
            },
        }
        for ticket_id, text in tickets.items()
    ]


def compare_cost(n_requests: int, in_tokens: int, out_tokens: int, price_in=4.0, price_out=20.0) -> None:
    standard = n_requests * (in_tokens * price_in + out_tokens * price_out) / 1e6
    print(f"  {n_requests:,} requests: standard ${standard:,.2f} vs batch ${standard * 0.5:,.2f} (50% off)")


# ---------------------------------------------------------------------------
# Merging results. Iterate results, switch on result.type, and key by custom_id.
# Collect the ids that did not succeed. They are the input of a retry batch.
# "errored" can be a bad request (fix it before retrying) or a server error
# (retry as is). "expired" means the 24-hour window ran out.
# ---------------------------------------------------------------------------
def merge(results) -> tuple[dict, list[str]]:
    import json

    labels, retry = {}, []
    for r in results:
        if r["type"] == "succeeded":
            labels[r["custom_id"]] = json.loads(r["text"])["category"]
        else:
            retry.append(r["custom_id"])
    return labels, retry


def run_live(tickets: dict[str, str]) -> None:
    import anthropic

    client = anthropic.Anthropic()
    batch = client.messages.batches.create(requests=build_requests(tickets))
    print(f"  batch {batch.id}: {batch.processing_status}")

    # Poll with a long interval. A batch is for work that can wait, so a tight
    # loop only burns requests. Production code often polls from a scheduler, or
    # records the batch id and checks back later.
    while (batch := client.messages.batches.retrieve(batch.id)).processing_status != "ended":
        print(f"  ...{batch.request_counts.processing} still processing")
        time.sleep(60)

    flat = []
    for entry in client.messages.batches.results(batch.id):
        item = {"custom_id": entry.custom_id, "type": entry.result.type}
        if entry.result.type == "succeeded":
            item["text"] = next(b.text for b in entry.result.message.content if b.type == "text")
        flat.append(item)
    labels, retry = merge(flat)
    print("  labels:", labels, "\n  to retry:", retry)


if __name__ == "__main__":
    requests = build_requests(TICKETS)
    print(f"Built {len(requests)} batch requests; first custom_id = {requests[0]['custom_id']}")

    print("\nCost for a nightly job (800 input + 20 output tokens each):")
    for n in (1_000, 100_000):
        compare_cost(n, 800, 20)

    # Scripted results, deliberately out of order and with one expired request,
    # to show why merging must key by custom_id.
    scripted = [
        {"custom_id": "t-003", "type": "succeeded", "text": '{"category": "billing"}'},
        {"custom_id": "t-001", "type": "succeeded", "text": '{"category": "damage"}'},
        {"custom_id": "t-004", "type": "expired"},
        {"custom_id": "t-002", "type": "succeeded", "text": '{"category": "account"}'},
    ]
    labels, retry = merge(scripted)
    print("\nMerged by custom_id:", labels)
    print("Build a retry batch for:", retry)

    if "--live" in sys.argv:
        print("\nLive batch:")
        run_live(TICKETS)
