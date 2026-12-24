"""
Add few-shot examples for varied document formats, and score the result.

The prompt with examples is compared with the plain one, field by field.
  - The examples are in extraction/examples.py.
  - evals/field_scores.py scores both prompts against the labels.

Run:
  python -m extraction.few_shot          scripted replies, no key needed
  python -m extraction.few_shot --live   real Claude, with your key
"""

from __future__ import annotations

import json

from extraction.examples import EXAMPLES
from extraction.extract import as_document


# The tool of batch/ and review/ also asks for a confidence.
#   - An invented number in an example would be copied, so the examples
#     leave it out, and this line says so.
#   - Otherwise they would contradict the tool.
NOTE = ("These examples show how to read each format. They leave out confidence: if your tool asks for it, "
        "judge it for each document yourself.")


def with_examples(text: str) -> str:
    """The prompt of every document on its way to the ledger."""
    # Step 2: Use the examples to demonstrate correct handling of varied document structures, tagged apart from the document.
    #
    #   The examples are full of numbers too: 40 pounds a hedge trim, 3.60 for coffee, a discount of -1.00. If they ran into the real document, Claude could take an example's number for the document's own.
    #
    #   Good practice: wrap few-shot examples in their own XML tags, apart from the real input, so Claude can tell an example's values from the input's own.
    #   Bad practice: pasting examples straight above the real input with no tags: Claude can't see where they end, and values from an example leak into the answer.
    #
    #   So each example sits in its own <example> tag, all of them inside <examples>, and the real document comes after them in <document>: with_examples(text) builds that prompt for every document on its way to the ledger.
    # Each example gets its document, the reason for its answer in <why>, and its record as JSON, the way the tool should receive it.
    shots = "\n".join(f"<example>\n<document>\n{e['document']}\n</document>\n<why>{e['why']}</why>\n"
                      f"<record>{json.dumps(e['record'])}</record>\n</example>" for e in EXAMPLES)
    # NOTE says the examples leave out confidence, so Claude judges that itself; as_document(text) adds the real document after them.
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
