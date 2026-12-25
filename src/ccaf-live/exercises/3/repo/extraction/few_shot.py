"""
Adds two worked examples to the prompt and measures what they change.

  - The examples cover papers laid out in different formats.
  - Four other papers are scored without and with the examples.
  - The batch sends this same prompt.

Run:
  python -m extraction.few_shot          scripted replies, no key needed
  python -m extraction.few_shot --live   real Claude reads four papers
                                         twice: 8 calls
"""

from __future__ import annotations

import json

from extraction.extract import SYSTEM, ask, extract
from extraction.scoring import wrong_fields
from papers.library import EXAMPLES, FORMAT_TESTS

SCORED = ("study_type", "published", "sample_size", "cited_works")


#   Good practice: show the model a few worked examples that cover each layout your documents come in, each with the right answer and why, not only a description of the field.

#   Bad practice: only describing the field ("the sample size"): the model may take the number invited instead of the number analysed, or miss a number in a table.

# with_examples(): the system prompt with the two worked examples added.
#   def with_examples()  makes a function with this name; compare() and
#                        batch/submit.py call it
#   -> str               returns SYSTEM, then the examples in <examples>
def with_examples() -> str:
    # Step 1:

    # For each of the EXAMPLES, an f-string writes an <example> block: the paper, its right record as JSON and the reason (the brackets are a short for loop).
    #   for e in EXAMPLES      office-plants, then quiet-rooms
    #   {e['text']}            the paper, inside <document> tags
    #   json.dumps(e['gold'])  the right record, as JSON text
    #   {e['why']}             why: "sample_size is the people analysed
    #                          (58), not the people invited (70). ..."
    #   [...]                  a list with one block for each example
    shown = [f"<example>\n<document>\n{e['text']}\n</document>\n<record>{json.dumps(e['gold'])}</record>\n"
             f"<why>{e['why']}</why>\n</example>" for e in EXAMPLES]

    # We return the usual SYSTEM text with the examples after it, inside <examples> tags, so the prompt is the only thing that changes.
    #   SYSTEM + ...      the plain prompt comes first
    #   "\n".join(shown)  the example blocks, one under another
    return SYSTEM + "\n\n<examples>\n" + "\n".join(shown) + "\n</examples>"


def correct_fields(client, system: str, log=lambda line: None) -> int:
    """Extract every test paper with this system prompt, and count the fields that match the label."""
    correct = 0
    for paper in FORMAT_TESTS:
        found = extract(client, ask(paper["text"]), system=system)
        wrong = wrong_fields(found, paper["gold"], SCORED)
        correct += len(SCORED) - len(wrong)
        wrong = [f"{f} (null)" if found and found[f] is None else f for f in wrong]
        log(f"{' + '.join(paper['format'])}: {'wrong: ' + ', '.join(wrong) if wrong else 'all right'}")
    return correct


#   Good practice: measure the current prompt on fixed test inputs before you change it, so you can show the change helped and was worth its extra tokens.

#   Bad practice: adding examples with no baseline score: you can't tell whether they helped, did nothing, or only made every request longer and more costly.

# compare(): counts the correct fields without and with the examples.
#   def compare(...)    makes a function with this name; main() calls it
#   client              the connection to the model, or scripted replies
#   say=print           where the [n] lines go; main() hands its own
#   -> tuple[int, int]  returns both counts: before, then after
def compare(client, say=print) -> tuple[int, int]:
    # Step 3:

    # We print that the baseline comes first.
    say("[3] without examples")

    # correct_fields() extracts every paper in FORMAT_TESTS with the plain SYSTEM prompt and counts the fields that match the label.
    #   SYSTEM                the prompt without examples
    #   log=lambda line: ...  a small function: each line it gets is
    #                         printed with say(), after "[3]   "
    before = correct_fields(client, SYSTEM, log=lambda line: say(f"[3]   {line}"))

    #   Good practice: test a prompt change on documents that are not among its examples, so a higher score means the model learned the rule, not copied a shown answer.

    #   Bad practice: scoring on the example documents themselves: the model can repeat the answer it was shown, so the score rises and proves nothing.

    # Step 4:

    # We print that the run with examples comes next.
    say("[4] with examples")

    # We run the same papers again with the same client and tool; only the system prompt changes, to with_examples().
    #   with_examples()       the prompt with the two worked examples
    #   log=lambda line: ...  prints each line after "[4]   "
    after = correct_fields(client, with_examples(), log=lambda line: say(f"[4]   {line}"))

    # We return both scores to main(), which compares them.
    return before, after


def main() -> None:
    from claude_env import LIVE, get_client
    from demo import few_shot_replies
    from demo.checks import check
    from explain import explained

    say = explained({
        1: "Two examples cover all four formats. Each one gives the reason for the choice that is easy to get wrong.",
        2: "Each field is compared with a record a person made. A wrong field and its format show what the next example needs.",
        3: "First the baseline: new papers, no examples. Without it you couldn't say whether the examples helped.",
        4: "Only the prompt changes. The test papers are not among the examples, so copying an answer can't raise the score.",
    })
    for e in EXAMPLES:
        say(f"[1] {e['id']}: {' + '.join(e['format'])}")
    say(f"[2] scored on: {', '.join(SCORED)}")
    total = len(FORMAT_TESTS) * len(SCORED)
    before, after = compare(get_client(few_shot_replies.SCRIPT), say)
    say(f"[4] correct fields: {before} of {total} before, {after} of {total} after")
    if not LIVE:
        print("    These counts come from planted mistakes: they show how to\n"
              "    measure, not how much examples help. Use --live for that.")
    elif before == total:
        print("    Nothing to improve on these papers: try harder ones, or\n"
              "    leave the examples out and save the tokens.")

    print()
    taught = {f for e in EXAMPLES for f in e["format"]}
    check("the examples cover every format in the test papers", all(set(p["format"]) <= taught for p in FORMAT_TESTS))
    check("no test paper is also an example", not {p["text"] for p in FORMAT_TESTS} & {e["text"] for e in EXAMPLES})
    check("the score with examples is higher, or was already full", after > before or after == total)


if __name__ == "__main__":
    main()
