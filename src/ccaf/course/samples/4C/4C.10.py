"""4C.10 · Batch Processing at Scale

Problem: A backlog of support tickets each needs a category and a drafted reply,
and nobody is waiting on the answers. Sending them as one synchronous call each
pays full price for every token. Results of a bulk job can come back in any
order, some requests error, are canceled or expire, and resending a request
that is itself invalid only fails again.

Solution: Support tickets classified and answered through the Message Batches
API, at half the token price: one request per ticket with a cached shared system
prompt and structured output, polling until the batch ends, results matched by
custom_id, and one resubmission, as a new and smaller batch, of the requests
that can succeed on a second try. Invalid requests are recorded as failed and
not resent.

Flow:
  Submit:  one request per ticket -> shared cached system prompt -> create the batch
  Wait:    poll the batch -> still processing, sleep ↺
  Collect: match by custom_id -> parse the successes -> invalid fails, others retry
  Retry:   retryable requests -> resubmit once, smaller batch -> still failing is final

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json parses each reply; time spaces out the polls.
import json
import time

# The Anthropic SDK, and the MessageBatch type that submit() returns.
import anthropic
from anthropic.types.messages import MessageBatch

# The model to call, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()

# MESSAGE BATCHES: 50% off every token, and the discount stacks with prompt caching.
# Up to 100,000 requests or 256 MB per batch. Most batches end within an hour;
# requests not processed within 24 hours expire. Results stay available for 29 days.
# Each request is single-shot (no tool loop) and nobody waits on it, so this is for
# offline work: backfills, nightly triage, evals. Keep user-facing calls synchronous.

# The backlog: ticket id -> customer message. The ids become the requests' custom_ids.
TICKETS = {
    "T-101": "Order A-1001 arrived with a cracked SKU-7 lamp. I want a refund.",  # refund
    "T-102": "Where is A-1002? Tracking hasn't moved for 6 days.",  # shipping
    "T-103": "Is the SKU-7 lamp dimmable?",  # product
    "T-104": "I can't log in: the password reset email never arrives.",  # account
    "T-105": "Please send A-1003 to 4 Elm Street instead.",  # shipping
    "T-106": "Just wanted to say the packaging on A-1004 was lovely. Thanks!",  # other
}
# SHARED, CACHED SYSTEM PROMPT: identical in every request, so requests can read it
# from the cache, and cache reads get the batch discount too. Requests in a batch run
# concurrently, so cache hits are best-effort. Caching needs a prefix of at least 512
# tokens on Opus 5.5; a real prompt with the full policy and examples gets there.
SYSTEM = [{"type": "text", "cache_control": {"type": "ephemeral"}, "text": (  # cache it
    "You triage email for a small online shop that sells home goods. Pick the "
    "category of the customer's main request and draft a short, friendly reply that "
    "the support team checks before sending. Refunds for damaged items go back to "
    "the original payment method within 5 business days.")}]  # the refund policy
# The reply's shape: a category from a closed set, and the draft reply.
SCHEMA = {
    "type": "object",
    "properties": {
        "category": {"type": "string",  # the routing label
                     "enum": ["refund", "shipping", "product", "account", "other"]},
        "reply": {"type": "string"}},  # the draft the support team checks
    "required": ["category", "reply"],
    "additionalProperties": False,
}


# Steps 1-3: builds one request per ticket and submits them all as one batch.
def submit(ticket_ids: list[str]) -> MessageBatch:
    # CUSTOM_ID ties each result to its ticket: 1-64 of [a-zA-Z0-9_-], unique.
    # Step 1: one request per ticket, each holding a full Messages API call in "params".
    requests = [{"custom_id": tid, "params": {
        "model": MODEL, "max_tokens": 16000, "system": SYSTEM,  # Step 2: shared, cached
        "messages": [{"role": "user", "content": TICKETS[tid]}],  # this ticket only
        "output_config": {"effort": "low",
                          "format": {"type": "json_schema", "schema": SCHEMA}},
    }} for tid in ticket_ids]
    batch = client.messages.batches.create(requests=requests)  # Step 3: one call for all
    print(f"{batch.id}: {len(requests)} requests submitted")
    return batch


# Steps 4-5: polls the batch until it ends, sleeping between polls.
def wait(batch_id: str, every: float = 60, max_polls: int = 60) -> None:
    """Poll until the batch ends. Past max_polls a real job exits and comes back
    later with the batch id: the batch keeps running on the server either way."""
    for _ in range(max_polls):  # ↺ poll, sleep, poll again
        batch = client.messages.batches.retrieve(batch_id)  # Step 4: poll the batch
        if batch.processing_status == "ended":
            c = batch.request_counts  # how the requests ended, by outcome
            print(f"  ended: {c.succeeded} succeeded, {c.errored} errored, "
                  f"{c.canceled} canceled, {c.expired} expired")
            return
        time.sleep(every)  # Step 5: still processing, so sleep and poll again
    raise TimeoutError(f"{batch_id} still processing after {max_polls} polls")


# Steps 6-8: sorts a finished batch's results into answers, failures and retries.
def collect(batch_id: str, answers: dict, failed: dict) -> list[str]:
    """Sort results into answers and failures; return the ids worth resubmitting."""
    retry = []  # ids worth a second try
    # Step 6: results come back in any order, not request order: match them by custom_id.
    for r in client.messages.batches.results(batch_id):
        tid, result = r.custom_id, r.result
        # Step 7: a succeeded request still needs a normal end before its JSON is used.
        if result.type == "succeeded":
            msg = result.message
            if msg.stop_reason != "end_turn":  # refusal or max_tokens: no valid JSON
                failed[tid] = f"stopped early: {msg.stop_reason}"
                print(f"  {tid}: succeeded, but {failed[tid]}")
                continue
            # The reply is JSON that fits SCHEMA: a category and a draft.
            text = "".join(b.text for b in msg.content if b.type == "text")
            answers[tid] = json.loads(text)
            cached = msg.usage.cache_read_input_tokens or 0  # the shared prompt, reused
            print(f"  {tid}: succeeded, {cached} input tokens read from cache")
        # Step 8: an invalid request fails for good; any other error may work next time.
        elif result.type == "errored":
            kind = result.error.error.type  # e.g. invalid_request_error, api_error
            print(f"  {tid}: errored ({kind})")
            if kind == "invalid_request_error":
                failed[tid] = kind  # the request itself is wrong: resending fails
            else:
                retry.append(tid)  # api_error, overloaded_error: may work next time
        else:  # canceled or expired: the request never ran, so it is safe to resend
            print(f"  {tid}: {result.type}")
            retry.append(tid)
    return retry


# Submit every ticket, wait, collect, resubmit the retryable ones once, then report.
if __name__ == "__main__":
    answers: dict[str, dict] = {}  # ticket id -> parsed reply
    failed: dict[str, str] = {}  # ticket id -> why it has no answer
    batch = submit(list(TICKETS))  # steps 1-3
    wait(batch.id)  # steps 4-5
    retry = collect(batch.id, answers, failed)  # steps 6-8
    if retry:  # Step 9: some requests can succeed on a second try
        # Step 10 (RESUBMIT ONCE): only the retryable requests, as a new, smaller batch.
        batch = submit(retry)
        wait(batch.id)
        for tid in collect(batch.id, answers, failed):  # whatever is still retryable
            failed[tid] = "failed twice"  # Step 11: no third try

    # Report every ticket in its original order, answered or not.
    print("\nResults, in ticket order")
    for tid in TICKETS:
        if tid in answers:  # the category and the start of the draft
            print(f"  {tid} {answers[tid]['category']:9} {answers[tid]['reply'][:50]}")
        else:
            print(f"  {tid} not done: {failed[tid]}")
