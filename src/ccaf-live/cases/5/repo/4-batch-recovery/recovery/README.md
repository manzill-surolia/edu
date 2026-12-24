# recovery · What failed, why, and what goes out again

| File | Exam page | What it does |
| --- | --- | --- |
| `run.py` | C5.4 | The program: the whole batch again (the wrong way), then the recovery |
| `batches.py` | C5.4 | `first_batch()`, one request for each pull request; `wait()`; `counter()`, which counts tokens |
| `request.py` | C5.4 | One request, `custom_id()` and the way back `read_id()`, `read_tests()` |
| `causes.py` | C5.4 | `judge()` finds the cause of a failure, `FIX` has the fix for it |
| `chunks.py` | C5.4 | `chunks()` cuts a file between its functions, `split()` finds the number of chunks |
| `night.py` | C5.4 | `Night`: takes in the results of all batches, plans the next one, puts the chunks together |
| `report.py` | C5.4 | What is done and what is open, as data and as text |

| What came back | Cause | The next batch gets |
| --- | --- | --- |
| `invalid_request_error`, and the tokens are over the window | too long | chunks of the file |
| `succeeded` with `max_tokens` | cut off | the same request with twice the room |
| `api_error`, `overloaded_error`, `timeout_error`, `rate_limit_error` | server error | the same request |
| `expired`: the 24 hours were over | expired | the same request |
| `succeeded` with `schema_enforcement_failed`: the answer didn't match the schema | `schema_enforcement_failed` | the same request |
| `invalid_request_error`, and the tokens fit | invalid request | nothing: a person |
| `canceled`, `refusal`, an error with the key or the bill | that word itself | nothing: a person |

A higher `max_tokens` helps in one row only. It is the room for the answer. An input that is too long stays too long,
whatever `max_tokens` says.

| `custom_id` | What it means |
| --- | --- |
| `pr-1064` | The whole file of pull request 1064 |
| `pr-1064-chunk-2of3` | The second of three chunks of it |

The results don't contain the request. Both the pull request and the place of the chunk have to be in the `custom_id`,
in at most 64 letters, digits, `-` and `_`.

**Remember:** the cause picks the fix. The same request again helps only when nothing was wrong with it.
