# 01-tools · designing the tools themselves

Three files, one per syllabus topic. Each runs offline (`python <file>`), and has a `--live` mode that
calls Claude with the same tools.

- `descriptions_as_routing.py` (4.1): the description is the router. Vague vs. precise descriptions for
  overlapping tools, and a lint that catches the usual mistakes.
- `input_schema_design.py` (4.2): one fact per field, enums for closed sets, formats and patterns,
  `required`, `additionalProperties: false`, and `strict: true`.
- `errors_and_idempotency.py` (4.3): structured `is_error` results Claude can act on, idempotency keys so
  a retried call doesn't charge twice, and partial success reported item by item.

Exam reflex: when a question says "Claude keeps calling the wrong tool", the answer is almost always
"improve the tool descriptions" (or merge/split overlapping tools), not "add few-shot examples" or
"fine-tune".
