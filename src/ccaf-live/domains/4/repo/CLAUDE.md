<!--
Domain 4 · The project's memory for Claude Code: the desks of Oakrow Bookkeeping
What it is for: Claude Code reads this file at the start of every session in this folder, so a change follows the
project's own rules. It is guidance for whoever edits the code; it enforces nothing at run time.
Parts: how to run and test, the rules that hold in every program, where a new part goes.
-->
# Oakrow's desks

Claude reads for a bookkeeping office: the invoices of the suppliers, and the changes to paydesk, the program that pays them.
One program per folder.

- Run a program with `python -m folder.module`, for example `python -m criteria.review_desk`. Without `--live` it uses
  scripted replies. Run `python -m unittest` before you finish a change.
- **What a review may report is written in `criteria/rules.md`** for one file and in `review/across.md` for two, and nowhere else.
  The names under "Report" are the categories of the schema, and the levels are only in `criteria/rules.md`. A new name needs an
  example, and the example may not come from a pull request in `backend/`.
- Never add words like "be careful" or "only what matters" to a prompt. Name what to report and what to leave out.
- After a change to the rules run `python -m criteria.review_desk` and `python -m review.pass_desk`. No problem may be missed
  because of it.
- **Every review goes out through `review_request()` and comes back through `read_findings()`**, in `criteria/request.py`. A review
  that broke off raises `NotReviewed` and goes to a person. It is never an empty list.
- **Worked examples are in `examples/*.md`** and reach Claude through `with_examples()` in `examples/prompt.py`. Each has a reason in
  `<why>`. Write one for a field or a layout that goes wrong, never for one that is read well, and never from a document, change
  or question in `backend/`. Then run `python -m examples.example_desk`.
- **A record goes on the pay list only through `file_record()`** in `examples/example_desk.py`. A gap goes to a person, and one invoice
  is on the list once.
- **What a record looks like is written in `extraction/tools.py`.** Every field is required, and a value that a document may not have can
  be null. An enum ends with "other" and has a field for the detail. Keep `minimum`, `oneOf` and `nullable` out: the API answers them
  with a 400 error in a strict tool.
- Send `tool_choice` `auto` to the default model, never `any` or a named tool: it refuses both. `record_of()` in `extraction/request.py`
  checks that a call came. Only `choice_for()` there forces a tool, and only on a model that takes it, never with `thinking` "enabled". Only an invoice whose lines agree with its total may reach `file_record()`. In `validation/` one
  without any line amounts may too, because `check()` has looked for them in the document.
- **A record is checked by `check()` in `validation/checks.py`**, and an error goes back through `checked_record()` in
  `validation/retry.py`. A new check names the field and both values, and gives the finding a pattern. Ask again only when
  `evidence()` finds something in the document. Never repeat a request that says nothing new, and never correct a value in code.
- When two values disagree, keep both and hand them to a person. In a conversation only add messages at the end.
- **What goes in a batch is decided by `way()` in `batches/plan.py`**: only work that has at least 25 hours and needs none of our tools on
  the way. The review of a change always goes now. Plan with 24 hours for a batch, never with the usual hour.
- **Find a result by its `custom_id`**, the name of its document, never by its place in the list. Send again only what failed. A new cause
  gets a line in `instead()` in `batches/failures.py`; one that no other try can repair goes to a person.
- **A change with several files goes through `review()` in `review/pass_desk.py`.** Every pass is a new instance: one message, one
  question. Never put the author's words, an earlier reply or the findings of another pass in it. Only the check gets the claims.
  An empty list of comments goes out only when no pass is missing and no finding waits for a person.
- **The level decides where a finding goes, in `route()` in `review/routing.py`.** A low confidence brings a person and hides nothing.
  A limit is measured by `limit()` in `review/measure.py`, never typed in. A kind or a field that nobody has measured is checked.
- `backend/decisions.py`, `backend/invoices.py`, `backend/questions.py` and `backend/read_again.py` hold what people decided, read and
  counted. Never change them to make a score better.
- The `old_desk.py` in `criteria/`, `extraction/`, `validation/`, `batches/` and `review/` is wrong on purpose; never use or repair one.
- Judge a run by `COMMENTS`, `PAY_LIST`, `RECEIPTS` and `HANDOVERS` in `backend/store.py` and by the score, never by what a reply says about itself.
- The scripted replies in `demo/` prove what the code does. Never call their counts a measurement of Claude.
- Imports of `anthropic` stay inside the `--live` path, so that the scripted runs need no key and no SDK.
- Never read or print `.env`.
