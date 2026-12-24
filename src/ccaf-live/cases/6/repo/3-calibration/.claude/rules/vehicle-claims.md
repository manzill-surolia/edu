---
# The team's rule for vehicle claims: examples, a confidence per field,
# thresholds from labelled claims.
#   - Loaded by: Claude Code, when Claude reads or edits a file that
#     matches paths below, such as extraction/prompt.py.
#   - So the rule is there when the prompt or a threshold changes, and
#     costs no context in other work. Nobody calls it.
#   - Parts: the examples, the confidence, the thresholds.
#   - Claude Code removes the frontmatter, these comments included,
#     before the rule reaches Claude.
paths:
  - "extraction/**/*"
  - "calibration/**/*"
  - "review/**/*"
---
# Vehicle claims

With the old prompt, vehicle claims were 78% right. Medical and property claims were above 90%.

## Examples in the prompt

Keep 3 or 4 examples in `extraction/prompt.py`, each with its reason. Together they show:

- a claim that gives everything
- a missing or unclear value: null, with a flag
- a range for the amount: null, neither end and not the middle
- a long model name that must not be cut short

A new kind of mistake gets a new example, or replaces one that is no longer needed. Write the example yourself. Never copy a
claim from `claims/`: those are the test.

## Confidence

- Every field has its own confidence. Most doubt is in `claimAmount`, `dateOfLoss` and `vehicleModel`.
- A claim counts with its weakest field, never with the average of its fields.

## Thresholds

- Never type in a threshold, the confidence a claim needs to be automatic: not in code, a prompt or this rule.
  `calibration/thresholds.py` works it out from the labelled claims.
- After a change of the prompt, the examples or the model, extract the labelled claims again (`--live`) and use the new
  threshold. The old one belongs to the old prompt.
- Report accuracy per claim type. Never one number for all claims.
