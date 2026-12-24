# batches · Task 4.5: half the price for work that can wait a day

| File | What it does |
| --- | --- |
| `batch_desk.py` | The program. `run_night()` sends today's documents and takes them to the end, round after round |
| `plan.py` | `way()` decides: now or a batch. `slack()` and `every()` say when a batch has to leave, and how often. `cost()` compares |
| `send.py` | `review_now()` with its time limit, `run_batch()`, and `send_now()` for the failures when there is no time for a batch |
| `failures.py` | Why a request gave no record that can be used, and what goes out instead |
| `pages.py` | A document that is too long: a request for each page, and one record of all of them |
| `sample.py` | `try_on_sample()` sends a new prompt to three documents as calls; `full_batch()` builds the batch only when all pass |
| `old_desk.py` | The desk before: one batch for everything, results by their position, and all of it again |

```
work --> way(): needed in less than 25 hours, or with our own tools on the way?
  yes --> an ordinary call: the full price, an answer in minutes
  no ---> a batch: half the price, finished within 24 hours
            each request is named after its document (custom_id)
            each result finds its document by that name
              a record --> check() of Task 4.4 --> the pay list, or a person
              no record, or a wrong one --> the cause decides what changes
                 --> only these go out again: a batch if there is time, else calls
```

| Work | Needed in | Way | Why |
| --- | --- | --- | --- |
| Review of a change | 5 minutes | now | Nobody can merge before it is there |
| Office question | 1 minute | now | Somebody waits at the screen |
| Tracing a payment | 36 hours | now | Claude searches the mail and reads the ledger, turn by turn. Each turn would be a batch of its own |
| Invoice | 30 hours | batch | The shops were promised 30 hours, not one |
| Report for a shop | 5 days | batch | Nobody reads it before next week |

| What came back | In the run | What goes out again |
| --- | --- | --- |
| `errored`, a server error, or `expired` | QC-77 | The same request: nothing was wrong with it |
| `errored`, `invalid_request_error`, and the document has pages | PF-9060 | One request for each page |
| `errored`, `invalid_request_error`, one page | in the tests | Nothing. The request has a mistake, so a person looks |
| `canceled`, or `succeeded` with a `refusal` | in the tests | Nothing. Somebody stopped it, or Claude won't do it, so a person looks |
| `succeeded`, but cut off by `max_tokens` | in the tests | The same, with more room |
| `succeeded`, but the check finds an error | NL-0912 | The conversation so far, with the exact error behind it |
| `succeeded`, and the document disagrees with itself | LC-310 | Nothing. A person gets both values |

| When does a batch have to leave? | The sum |
| --- | --- |
| For a pay run at 2 PM | 24 hours before is 2 PM, and nothing is left for what failed. So 1 PM the day before |
| For a promise of 30 hours, with new invoices all day | 30 less 24 less 1 for a repair is 5. Every 4 hours fits into a day, and leaves 2 |

- **What a batch promises:** it ends within 24 hours. Most end within an hour, but nobody can plan with that. The size makes no
  difference to the promise: a batch with one request has the same 24 hours.
- **Why is the custom_id not the invoice number?** Nobody knows the number before the document is read, and HP-4417 came in twice today.
  The name under which a document came in is there from the start, and it is there once. A custom_id takes letters, digits, `-` and
  `_`, up to 64 of them, and each one only once in a batch. `check_names()` looks at that before anything is sent.
- **"Too long" has no error type of its own.** It is an `invalid_request_error`, like a mistake in the request, and the words of a
  message can change. So the code asks what it can find out: does the document have pages to send one by one? Counting the tokens
  before the first batch is free ([Token counting](https://platform.claude.com/docs/en/build-with-claude/token-counting)), and it
  saves a round.
- **Why does the error go into the next batch?** Your code can't act in the middle of a batch request. So the check runs when the
  batch has ended, and the next request holds the whole conversation. Anthropic's own server tools, such as web search, do run
  inside a batch request.
- **What is billed:** only `succeeded`. That includes an answer that was cut off or is wrong. So a new prompt goes to a few documents
  first (step 8): `try_on_sample()` sends it to `SAMPLE` as ordinary calls, the check of `validation/` reads each first answer,
  and `full_batch()` returns no requests while one of them fails. A mistake in a prompt would cost a whole batch, and up to a day.
  In the run, one rule more for dates with dots turns 2 of 3 first answers that pass into 3 of 3.
- **The review has a limit of its own:** two tries of 140 seconds. Without an answer the merge stays closed. An empty list of
  comments would say "reviewed, nothing found", and that is not true.
- **Limits:** 100,000 requests or 256 MB for one batch, and the results are there for 29 days
  ([Batch processing](https://platform.claude.com/docs/en/build-with-claude/batch-processing)).
- **The prices in `plan.py`** are those of Claude Opus 5.6 in December 2026
  ([Pricing](https://platform.claude.com/docs/en/about-claude/pricing)). The month of work in `backend/workloads.py` is made up.

With `--live` the review and the batch are real, and the program looks once a minute until the batch has ended. That can take minutes or a
day. If you stop the program, the batch goes on: its id is in the output, and the Claude Console has its results. No document here
is really too long, so PF-9060 most likely comes back whole. The BEFORE part stays scripted: it would pay for the same answers twice.

**Remember:** a batch is for work that nobody waits for. Plan with the full 24 hours, and send again only what failed.
