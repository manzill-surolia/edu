<!--
C6.4 · The project's memory for Claude Code: when a claim may go into a batch, and what a failed request needs
What it is for: Claude Code reads this file at the start of every session in this folder, so a change to the routing or the
recovery keeps these rules. The program never sends it to Claude; in the program the rules are routing/ and recovery/.
Parts: how to run, when to use a batch, failures and what helps, where each thing goes.
-->
# Insurance claims: now, or in a batch

Extracts insurance claims. Claims that a reviewer waits for go through the Messages API, the others through the Message
Batches API at half the price.

- Run it with `python -m routing.day` (scripted replies) and test it with `python -m unittest` before you finish a change.

## When to use the Message Batches API

- Yes: nobody waits for the result. A report for tomorrow, a weekly check, an archive that has to be read once.
- No: a person or a program waits. A review that starts today, a customer in a chat, a check before a merge.
- "It is usually done within an hour" is no reason. A batch may take 24 hours.
- When you don't know who waits, send it now.

## When a request gave no record

| Cause | Recovery |
| --- | --- |
| `invalid_request_error`, and the document is long | Cut it into parts, one request for each |
| `invalid_request_error`, and the document is short or a scan | Never send it again as it is. A person looks into it |
| `expired`, `api_error`, `overloaded_error`, `rate_limit_error` | The same request again |
| `succeeded` without a tool call | The request again, with a firmer instruction |
| `succeeded`, but cut off (`max_tokens`) | The request again, with more room, once |
| A refusal, `canceled`, or a cause that isn't in this table | A person |

## Where things go

- A new cause goes into `next_requests()` in `recovery/next_step.py`, with a test. Until then a person gets the claim.
- Send only the failures again. Every request has a `custom_id`, and `process()` in `routing/day.py` looks up its claim.
- A claim is saved whole or not at all: never save a record while one of its parts is missing.
- Both paths use the request from `extraction/request.py`. Don't write a second prompt for the batch.
- Never change a document or a label in `claims/` to make a test pass. Never read or print `.env`.
