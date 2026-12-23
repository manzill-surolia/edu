<!-- S5.3 · Few-shot examples and severity levels that stay put
The rating task alone. review/severity.py sends it with the snippets of evals/severity_snippets.json on stdin, without
their levels. The first pair of runs gets only this; the second pair also gets REVIEW.md, with its examples, through
--append-system-prompt. schemas/ratings.json fixes the answer's shape: a level, a reason and a fix for each snippet. -->
Rate each code snippet on stdin: high, medium, low, or none if a reviewer should say nothing.
