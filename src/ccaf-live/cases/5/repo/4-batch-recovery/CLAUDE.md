<!--
C5.4 · The project's memory for Claude Code: what a recovery may send again, and when a pull request is done
What it is for: Claude Code reads this file at the start of every session in this folder, so a change to the recovery
keeps its rules. The requests to Claude don't contain it: a batch request loads no files by itself.
Parts: how to run, the rules for the next batch, the rules for the results, what is made up.
-->
# Batch recovery

A night's batch of 200 test-writing requests, and the recovery of the ones that failed.

- Run it with `python -m recovery.run` (a pretend API) and test it with `python -m unittest` before you finish a change.
- **Never send a request again whose answer is good.** The next batch comes from `next_batch()` in `recovery/night.py` only.
- **Every fix has a cause.** A new kind of failure gets a line in `FIX` in `recovery/causes.py` and a test. Without a line
  it goes to a person. "The same again" is only for a request with nothing wrong in it.
- Go by `error.type` and by the token count. Never search the words of an error message: they can change.
- Match results by `custom_id`, never by position. `custom_id()` and `read_id()` in `recovery/request.py` belong together.
- **A pull request is done when all its chunks are good.** What is open stays in the report, with its reason.
- `chunks(source, of)` must give the same chunks every time. The next job builds a request again from its `custom_id`.
- `--live` costs money. Don't run it, or a command of `ci/job.py`, unless you were asked to.
- The numbers in `demo/pretend_api.py` are the case study's. Never read or print `.env`.
