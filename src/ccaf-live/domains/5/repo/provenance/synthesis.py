"""The report in a fixed shape, and a check of what stands in it.

The shape has a part for each kind of knowledge,
so a conflict or a gap can't be left out unnoticed.
  - The shape guarantees that the fields are there.
  - problems() checks whether they are right.
"""

from __future__ import annotations

import json
from dataclasses import asdict

from agent.answers import TEXT, ask_in_shape, list_of, shape
from context.case_facts import quiet
from provenance.compare import PARTS, part_of
from provenance.read_paper import Finding, numbers

SYNTHESIS = f"""You write a market report for the board of Reedmoor Bank, a small bank. The message has the questions, all findings, the \
papers that could not be read, and for each question the part of the report in which it belongs. The parts:
{chr(10).join(f"- {part}: {meaning}" for part, meaning in PARTS.items())}

Write one entry for each question, in its part. In findings, list all findings of the question, such as MF-1. The text has one or two short sentences:
- Give every figure that differs. Never choose one, and never write an average.
- changed_over_time: give each figure with its year.
- contested: say in why_they_differ how each source has measured, from the methods. Say "not known" if they don't show it.
- coverage_gaps: say what is not known, and name no findings.
Use no number that isn't in the findings of the entry, also no difference between two of them. Don't name sources \
or findings in the text: the program writes the source and the dates next to every figure."""


def report_shape(questions) -> dict:
    # Step 5: Give the report explicit sections distinguishing well-established findings from contested ones.
    #
    #   A report in free text can quietly leave out what is uncomfortable: the conflict about savings rates, or that nobody could read the credit union table. The board must see what is well established, what is contested and why, and what is not known.
    #
    #   Good practice: give Claude's report a fixed shape with a required list each for established, contested and unknown, so every part must be answered, even if empty.
    #   Bad practice: asking for a free-text report: Claude can smooth over a conflict or skip what is unknown, and the reader takes the answer as settled.
    #
    #   So the report has a fixed shape with a required list for every part, and a contested entry says why_they_differ from the sources' methods, preserving their methodological context: report_shape(questions) builds it.
    # question can only be one of the report's question keys, so every entry belongs to a question that was asked.
    question = {"type": "string", "enum": [*questions]}
    # Each entry has its text, its findings by number (MF-1, ...) and its question; the sources themselves stay in code.
    entries = lambda **more: list_of(shape(text=TEXT, **more, findings=list_of(TEXT), question=question))
    # One required list per part of PARTS, contested entries with why_they_differ: a part with nothing in it says so with [].
    return shape(**{part: entries(why_they_differ=TEXT) if part == "contested" else entries() for part in PARTS})


def problems(draft: dict | None, questions: dict[str, str], found: dict[str, list[Finding]]) -> dict[str, list[str]]:
    """question -> what is wrong with its entry"""
    if draft is None:
        return {question: ["there was no complete answer"] for question in questions}
    wrong = {}
    for question, findings in found.items():
        part = part_of(findings)
        mine = [(place, entry) for place in PARTS for entry in draft[place] if entry["question"] == question]
        if [place for place, _ in mine] != [part]:
            wrong[question] = [f"it needs one entry, in {part}"]
            continue
        # Step 6: Check that the synthesis keeps the structured claim-source mappings: compare each entry with its findings.
        #
        #   The synthesis agent must preserve and merge the claim-source mappings when it combines findings, but a fixed shape only guarantees the fields, not the truth. Here draft 1 leaves out 2.4% and 3.1% and writes 2.75, an average that no paper has.
        #
        #   Good practice: check each entry of Claude's structured output against its sources in code; a schema guarantees the fields, not that the numbers are true.
        #   Bad practice: trusting a draft because it fits the schema: a valid draft can still drop figures or add an average that no source has, as draft 1 does.
        #
        #   So code compares each entry with the findings behind it, and write_entries() sends a draft with a problem back once: problems(draft, questions, found) says what is wrong.
        # The one entry of this question: its text and, for a contested one, why_they_differ.
        entry = mine[0][1]
        text, why = entry["text"], entry.get("why_they_differ", "")
        # known is every number of the question and of its findings, their dates too; no other number may stand in the text.
        behind = (f"{f.claim} {f.quote} {f.method} {f.measured} {f.published}" for f in findings)
        known = numbers(" ".join([questions[question], *behind]))
        # missing is a figure the text dropped; own is a number no finding has: an average, a guess, or something from elsewhere.
        missing, own = {f.value for f in findings} - numbers(text), numbers(f"{text} {why}") - known
        # The entry must name exactly its findings' numbers, leave out no figure, add no number of its own, and have a text.
        checks = [
            (sorted(entry["findings"]) == sorted(f.number for f in findings),
             "it has to name " + (", ".join(f.number for f in findings) or "no findings")),
            (not missing, f"the text leaves out {' and '.join(f'{n:g}%' for n in sorted(missing))}"),
            (not own, f"no finding has {' or '.join(f'{n:g}' for n in sorted(own))}"),
            (bool(text.strip()) and (part != "contested" or bool(why.strip())), "a text is empty")]
        if bad := [problem for good, problem in checks if not good]:
            wrong[question] = bad
    return wrong


def write_entries(client, questions: dict[str, str], found: dict[str, list[Finding]], not_read: dict[str, str], log=quiet) -> dict[str, dict]:
    """question -> Claude's entry. One that didn't pass is left out, and the report then has the findings alone."""
    message = json.dumps({"questions": questions, "parts": {question: part_of(findings) for question, findings in found.items()},
                          "findings": [asdict(f) for findings in found.values() for f in findings], "not_read": not_read})
    log(f"[5] a shape with {len(PARTS)} required parts, for {len(questions)} questions")
    for draft_number in (1, 2):
        draft = ask_in_shape(client, SYNTHESIS, message, report_shape(questions))
        wrong = problems(draft, questions, found)
        reasons = "; ".join(f"{question}: {' and '.join(bad)}" for question, bad in wrong.items())
        log(f"[6] draft {draft_number}, " + (f"not accepted, {reasons}" if wrong else "accepted: every figure, and no other number"))
        if not wrong:
            break
        message += f"\n\nYour last answer was not accepted. {reasons}."
    return {entry["question"]: entry for part in PARTS for entry in (draft or {}).get(part, []) if entry["question"] not in wrong}
