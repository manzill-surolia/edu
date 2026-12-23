"""
E3.3 · Few-shot examples for papers that are laid out differently
Exercise 3 · Build a Structured Data Extraction Pipeline

WHAT THE EXAM TESTS
  - When instructions alone give uneven results, 2-4 targeted examples are the most effective fix.
  - Pick examples that differ in structure (inline citations or a bibliography, narrative or a table) and say WHY
    each answer is right, so that Claude learns the rule and not the one case.
  - Measure on papers that are not among the examples, with and without them.

EXAM TRAP
  Adding more examples of the format that already works, or testing on the examples themselves.

RUN
  python step3_few_shot.py          scripted replies, no key needed
  python step3_few_shot.py --live   real Claude reads four papers twice: 8 calls
"""

from __future__ import annotations

import json

from claude_env import LIVE, get_client, reply, tool_use
from papers import EXAMPLES, FORMAT_TESTS
from step1_extract import SYSTEM, ask, check, extract

SCORED = ("study_type", "published", "sample_size", "cited_works")


def with_examples() -> str:
    # Step 1: Each example shows the document, the right record, and the reason for the choice that is easy to get
    # wrong. Two are enough here because between them they cover all four formats.
    shown = [f"<example>\n<document>\n{e['text']}\n</document>\n<record>{json.dumps(e['gold'])}</record>\n"
             f"<why>{e['why']}</why>\n</example>" for e in EXAMPLES]
    return SYSTEM + "\n\n<examples>\n" + "\n".join(shown) + "\n</examples>"


def comparable(field: str, value):
    """Citations are a set: the order Claude lists them in doesn't matter."""
    return sorted((w["author"].casefold(), w["year"] or 0) for w in value) if field == "cited_works" else value


def wrong_fields(found: dict | None, gold: dict) -> list[str]:
    # Step 2: Score field by field against a record a person made. "Which field, in which format" tells you what
    # the next example should show. One pass/fail per paper would not.
    if found is None:
        return list(SCORED)
    return [f for f in SCORED if comparable(f, found[f]) != comparable(f, gold[f])]


def run(client, system: str, step: int) -> int:
    """Extract every test paper with this system prompt. Returns the number of correct fields."""
    correct = 0
    for paper in FORMAT_TESTS:
        wrong = wrong_fields(extract(client, ask(paper["text"]), system=system), paper["gold"])
        correct += len(SCORED) - len(wrong)
        print(f"[{step}]   {' + '.join(paper['format'])}: {'wrong: ' + ', '.join(wrong) if wrong else 'all right'}")
    return correct


def scripted(changes: dict[str, dict]) -> list:
    """Scripted Claude: the right record for each test paper, with these planted mistakes."""
    return [reply("tool_use", tool_use(f"t-{p['id']}", "record_study", {**p["gold"], **changes.get(p["id"], {})}))
            for p in FORMAT_TESTS]


# The mistakes these formats invite: counting everyone who enrolled, and copying the whole reference list.
MISTAKES = {
    "tea": {"sample_size": 95},
    "music": {"sample_size": 140, "cited_works": [{"author": "Farrow", "year": 2009}, {"author": "Dlamini", "year": 2013}]},
    "email": {"cited_works": [{"author": "Virtanen", "year": 2016}, {"author": "Reyes", "year": 2012}]}}
SCRIPT = scripted(MISTAKES) + scripted({})


def main() -> None:
    for e in EXAMPLES:
        print(f"[1] {e['id']}: {' + '.join(e['format'])}")
    print(f"[2] scored on: {', '.join(SCORED)}")
    client, total = get_client(SCRIPT), len(FORMAT_TESTS) * len(SCORED)

    # Step 3: The baseline: same papers, same tool, no examples. Without it you can't say the examples helped.
    print("[3] without examples")
    before = run(client, SYSTEM, 3)

    # Step 4: Only the system prompt changes. The test papers are new to Claude, so a better score means that the
    # rule carried over to other papers.
    print("[4] with examples")
    after = run(client, with_examples(), 4)

    print(f"[4] correct fields: {before} of {total} before, {after} of {total} after")
    if not LIVE:
        print("    These counts come from planted mistakes: they show how to\n"
              "    measure, not how much examples help. Use --live for that.")
    elif before == total:
        print("    Nothing to improve on these papers: try harder ones, or\n    leave the examples out and save the tokens.")

    print()
    taught = {f for e in EXAMPLES for f in e["format"]}
    check("the examples cover every format in the test papers", all(set(p["format"]) <= taught for p in FORMAT_TESTS))
    check("no test paper is also an example", not {p["text"] for p in FORMAT_TESTS} & {e["text"] for e in EXAMPLES})
    check("the score with examples is higher, or was already full", after > before or after == total)


if __name__ == "__main__":
    main()
