# Extraction pipeline

Turns research papers into study records with one extraction tool, `record_study`.

- Run any part with `python -m folder.module`, for example `python -m extraction.extract`. Without `--live` it uses scripted replies.
- Run the tests with `python -m unittest` before you finish a change.
- `--live` costs money: `review.routing` makes 40 calls and `batch.pipeline` submits a real batch. Ask before you use it.
- The record is defined once, in `schemas/study_record.py`. A field that a paper may leave out allows null.
- A new field also needs a value in every `gold` record in `papers/`, and a check in `extraction/verify.py`.
- Rules that a strict schema can't hold go in `validation/rules.py`.
- Never read or print `.env`.
