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
    # Step 1: Add few-shot examples demonstrating extraction from documents with varied formats.
    #
    #   A paper can give the same fact in different shapes. office-plants says it in a sentence ("We invited 70 clerks ... the analysis covers 58") with inline citations (Haddad, 2018); quiet-rooms puts the numbers in an Enrolled and Analysed table and cites [1] from a bibliography at the end. Told only "the sample size", Claude may take the 70 people invited, or give null when the number sits in a table; an example with the right record, and why, settles it.
    #
    #   Good practice: show Claude a few worked examples that cover each layout your documents come in, each with the right answer and why, not only a description of the field.
    #   Bad practice: only describing the field ("the sample size"): Claude may take the number invited instead of the number analysed, or miss a number in a table.
    #
    #   So each example is the document, the record a person made for it, and the reason for the choice that is easy to get wrong, all added after SYSTEM: with_examples() builds that system prompt from EXAMPLES.
    # Each paper in EXAMPLES (papers/few_shot/) becomes an <example>: the document, its gold record as JSON, and its why.
    shown = [f"<example>\n<document>\n{e['text']}\n</document>\n<record>{json.dumps(e['gold'])}</record>\n"
             f"<why>{e['why']}</why>\n</example>" for e in EXAMPLES]
    # The examples go after the usual SYSTEM text, so the prompt is the only thing that changes.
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
    # Step 3: Score a baseline first: detailed instructions alone, the same papers and tool, no examples.
    #
    #   To say the examples helped, you need a number to compare with. The four test papers in papers/layouts/, one for each mix of inline citations or bibliography with narrative or table, are first read with SYSTEM alone: in the scripted run it gets 12 of 16 fields right.
    #
    #   Good practice: measure the current prompt on fixed test inputs before you change it, so you can show the change helped and was worth its extra tokens.
    #   Bad practice: adding examples with no baseline score: you can't tell whether they helped, did nothing, or only made every request longer and more costly.
    #
    #   So every test paper goes through extract() with the plain SYSTEM prompt, and the fields that match the label are counted: correct_fields(client, SYSTEM, log) does it.
    say("[3] without examples")
    # correct_fields(client, system, log) extracts every paper in FORMAT_TESTS with this prompt and counts the fields that match.
    before = correct_fields(client, SYSTEM, log=lambda line: say(f"[3]   {line}"))

    # Step 4: Score again with the examples, to verify improved handling of structural variety.
    #
    #   The test papers are not the examples, and two of them mix the formats in a way no example does: inline-table has its numbers in a table like quiet-rooms, but cites inline like office-plants. A better score on them means Claude carried the rule over to new papers, not that it copied an answer it was shown.
    #
    #   Good practice: test a prompt change on documents that are not among its examples, so a higher score means Claude learned the rule, not copied a shown answer.
    #   Bad practice: scoring on the example documents themselves: Claude can repeat the answer it was shown, so the score rises and proves nothing.
    #
    #   So only the system prompt changes, to with_examples(), and the same papers are scored again: correct_fields(client, with_examples(), log).
    say("[4] with examples")
    # Same client, tool and papers as the baseline; both scores go back to main(), which compares them.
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
