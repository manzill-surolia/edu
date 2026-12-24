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


def with_examples() -> str:
    # Step 1: Show worked examples: document, right record, and the reason.
    #   Why: the reason teaches the choice that is easy to get wrong.
    #   - Two examples are enough: between them they cover all four formats.
    shown = [f"<example>\n<document>\n{e['text']}\n</document>\n<record>{json.dumps(e['gold'])}</record>\n"
             f"<why>{e['why']}</why>\n</example>" for e in EXAMPLES]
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


def compare(client, say=print) -> tuple[int, int]:
    """Correct fields without and with the examples."""
    # Step 3: Score a baseline: same papers, same tool, no examples.
    #   Why: without it you can't say the examples helped.
    say("[3] without examples")
    before = correct_fields(client, SYSTEM, log=lambda line: say(f"[3]   {line}"))

    # Step 4: Score again with the examples; change only the system prompt.
    #   Why: the test papers are new to Claude, so a better score
    #     means the rule carried over to other papers.
    say("[4] with examples")
    after = correct_fields(client, with_examples(), log=lambda line: say(f"[4]   {line}"))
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
