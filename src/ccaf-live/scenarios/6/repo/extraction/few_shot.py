"""
S6.3 · Few-shot examples for varied document formats
Domain 4 · Prompt Engineering & Structured Output (20%)

WHAT THE EXAM TESTS
  - When instructions alone give uneven results across layouts, add 2-4
    worked examples.
  - Each example shows a different format, and why the answer is what it
    is, so Claude can apply the same judgement to a layout it has not
    seen.
  - A required field comes back null although the document has it: add
    an example that shows where it is in that layout. Examples also cut
    down invented values.
  - Measure: score both prompts, field by field, on documents a person
    has labelled.

KEY IDEAS
  - Pick each example for a hard decision: amounts inside a sentence, a
    till line with "@", a discount row.
  - Distractor: "add more examples of the format that already works".
    Wrong: they teach nothing new.
  - Distractor: "write longer, more detailed instructions". Wrong when
    detailed instructions already give uneven results: one worked
    example shows the judgement that a rule can't put into words.
  - Distractor: "use the test documents as the examples". Wrong: Claude
    has then seen the answers, and the score means nothing.

RUN
  python -m extraction.few_shot          scripted replies, no key needed
  python -m extraction.few_shot --live   real Claude, with your key
"""

from __future__ import annotations

import json

from extraction.examples import EXAMPLES
from extraction.extract import as_document


# The tool of S6.5 and S6.6 also asks for a confidence. An invented number in an example would be copied, so the
# examples leave it out, and this line says so. Otherwise they would contradict the tool.
NOTE = ("These examples show how to read each format. They leave out confidence: if your tool asks for it, "
        "judge it for each document yourself.")


def with_examples(text: str) -> str:
    """The prompt of every document on its way to the ledger (S6.4 to S6.6)."""
    # Step 2: Examples go in their own tags, apart from the document, so their numbers are not mistaken for
    # its content. They show the record as the tool should receive it.
    shots = "\n".join(f"<example>\n<document>\n{e['document']}\n</document>\n<why>{e['why']}</why>\n"
                      f"<record>{json.dumps(e['record'])}</record>\n</example>" for e in EXAMPLES)
    return f"<examples>\n{NOTE}\n{shots}\n</examples>\n\n{as_document(text)}"


def main() -> None:
    from claude_env import LIVE, get_client
    from demo.few_shot_replies import SCRIPT
    from documents.reader import read_document
    from evals.field_scores import TEST_SET, compare
    from explain import explained

    say = explained({
        1: "Each example shows something that is hard to put in a rule, and gives the reason, so Claude can judge the same way.",
        2: "Tags keep the examples apart from the document. A test document can't be an example: Claude would see its answer.",
        3: "Both runs get the same documents, tool and instructions. Only the examples differ, so those are what we compare.",
        4: "Each field is compared with what a person wrote. A wrong field and its format show what the next example needs.",
    })

    for e in EXAMPLES:
        say(f"[1] {e['format']:<8} {e['shows']}")
    missing = set(TEST_SET.values()) - {e["format"] for e in EXAMPLES}
    leaked = {read_document(d) for d in TEST_SET} & {e["document"] for e in EXAMPLES}
    say(f"[2] {len(EXAMPLES)} examples; formats not covered: {len(missing)}; test documents used: {len(leaked)}")

    compare(get_client(SCRIPT), {"without examples": as_document, "with examples": with_examples}, log=say)
    if not LIVE:
        print("\nThese replies are scripted: they show how the scoring\nworks, not how much examples help. "
              "--live compares real\nreplies, but three documents are too few to prove it.")


if __name__ == "__main__":
    main()
