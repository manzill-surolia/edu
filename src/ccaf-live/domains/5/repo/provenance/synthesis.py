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

# Names for the types below, from the inside out.
# Several findings, in a list.
Findings = list[Finding]

# Each question -> its findings: {"loan_cost": [finding, finding]}
FindingsByQuestion = dict[str, Findings]

# What is wrong with one entry: the reasons, each a short text.
Reasons = list[str]

# Each question -> what is wrong with its entry: {"savings_rate": [reason]}
Problems = dict[str, Reasons]


#   Good practice: give the model's report a fixed shape with a required list each for established, contested and unknown, so every part must be answered, even if empty.

#   Bad practice: asking for a free-text report: the model can smooth over a conflict or skip what is unknown, and the reader takes the answer as settled.

# report_shape(): builds the fixed shape of the report, a JSON schema.
#   def report_shape(...)  makes a function with this name
#   questions              input: the questions; only their keys are used
#   -> dict                returns the schema, as a dict: one required list
#                          for each part of PARTS
def report_shape(questions) -> dict:
    # Step 5:

    # An entry's question must be one of the questions' keys.
    #   {"type": "string", ...}  in a JSON schema: the value is a text
    #   "enum": [...]            and it is one of the texts in this list
    #   [*questions]             * lays the keys of questions out as a list:
    #                            ["savings_rate", "loan_cost", ...]
    question = {"type": "string", "enum": [*questions]}

    # entries is a short function: it makes the shape of one part, a list of entries; the sources themselves stay in code.
    #   lambda **more: ...      a function without a def; more collects the
    #                           named values it is called with, as a dict
    #   shape(text=TEXT, ...)   one entry: an object with these fields
    #   **more                  adds the extra fields, if there are any
    #   findings=list_of(TEXT)  the entry's findings by number: ["MF-1"]
    #   question=question       the entry's question, as set up above
    #   list_of(...)            a list of such entries
    entries = lambda **more: list_of(shape(text=TEXT, **more, findings=list_of(TEXT), question=question))

    # One required list per part of PARTS, contested entries with why_they_differ: a part with nothing in it says so with [].
    #   {part: ... for part in PARTS}   a short for loop that makes a dict:
    #                                   each part -> the shape of its list
    #   entries(why_they_differ=TEXT)   entries with one more field, a text
    #   A if ... == "contested" else B  A for that part, B for the others
    #   entries()                       entries without an extra field
    #   shape(**{...})                  ** passes the dict's keys as fields:
    #                                   an object with five required lists
    return shape(**{part: entries(why_they_differ=TEXT) if part == "contested" else entries() for part in PARTS})


# problems(): checks the model's draft against the findings.
#   def problems(...)          makes a function with this name
#   draft: dict | None         input: the model's report, or None when no
#                              usable one came back
#   questions: dict[str, str]  input: each question's key -> its text
#   found: FindingsByQuestion  input: each question -> its findings
#   -> Problems                returns each question -> what is wrong with
#                              its entry; {} when all is right
def problems(draft: dict | None, questions: dict[str, str], found: FindingsByQuestion) -> Problems:
    # If no usable draft came back (None), every question gets the same reason.
    #   {question: [...] for ...}  a short for loop that makes a dict
    #   for question in questions  goes through the questions' keys
    #   ["there was no ..."]       each key's value: a list with one reason
    if draft is None:
        return {question: ["there was no complete answer"] for question in questions}

    # We start with no problems.
    wrong = {}

    # We go through each question with its findings.
    #   found.items()                  pairs: a question and its findings
    #   for question, findings in ...  takes each pair apart into two names
    for question, findings in found.items():
        # part_of(findings) says in which part the question belongs, decided by code.
        part = part_of(findings)

        # We collect every entry of the draft about this question, in any part, with the part it stands in.
        #   for place in PARTS         goes through the names of the parts
        #   for entry in draft[place]  then through each part's entries
        #   if ... == question         keeps the entries about this question
        #   (place, entry)             kept as a pair: the part, the entry
        mine = [(place, entry) for place in PARTS for entry in draft[place] if entry["question"] == question]

        # The question needs exactly one entry, in its own part; if not, we note it and go on to the next question.
        #   for place, _ in mine  takes each pair apart; _ is the entry,
        #                         which is not needed here
        #   [place for ...]       the parts in which its entries stand
        #   != [part]             true unless it is one part, the right one
        if [place for place, _ in mine] != [part]:
            # We note that it needs one entry, in that part.
            wrong[question] = [f"it needs one entry, in {part}"]

            # continue skips the checks below for this question.
            continue

        #   Good practice: check each entry of the model's structured output against its sources in code; a schema guarantees the fields, not that the numbers are true.

        #   Bad practice: trusting a draft because it fits the schema: a valid draft can still drop figures or add an average that no source has, as draft 1 does.

        # Step 6:

        # We take the one entry.
        #   mine[0]     the first pair of the list, and the only one
        #   mine[0][1]  the second value of that pair: the entry
        entry = mine[0][1]

        # We read the entry's text and its why_they_differ.
        #   text, why = A, B    fills two names at once, in this order
        #   entry["text"]       the value under "text"
        #   entry.get(..., "")  the value under "why_they_differ", or ""
        #                       when the entry has no such key
        text, why = entry["text"], entry.get("why_they_differ", "")

        # For each finding, one text with its claim, quote, method and dates.
        #   (... for f in findings)     a short for loop in round brackets:
        #                               it makes each text when it is used
        #   f"{f.claim} {f.quote} ..."  the five fields, spaces between them
        behind = (f"{f.claim} {f.quote} {f.method} {f.measured} {f.published}" for f in findings)

        # known is every number of the question and of its findings, their dates too; no other number may stand in the text.
        #   questions[question]  the question's own text
        #   [..., *behind]       a list: that text, then the findings'
        #                        texts, laid out one by one
        #   " ".join(...)        all of it as one text
        #   numbers(...)         the set of the numbers in that text
        known = numbers(" ".join([questions[question], *behind]))

        # missing is a figure the text dropped; own is a number no finding has: an average, a guess, or something from elsewhere.
        #   missing, own = A, B       fills two names at once, in this order
        #   {f.value for f in ...}    a set of the findings' figures
        #   - numbers(text)           takes away the text's numbers: what
        #                             is left was dropped
        #   numbers(f"{text} {why}")  the numbers of the entry's two texts
        #   - known                   takes away the known ones: what is
        #                             left is the entry's own
        missing, own = {f.value for f in findings} - numbers(text), numbers(f"{text} {why}") - known

        # The entry must name exactly its findings' numbers, leave out no figure, add no number of its own, and have a text: each check is a pair (passed?, reason).
        #   sorted(...) == sorted(...)  the same finding numbers, any order
        #   f.number for f in findings  the numbers: "MF-1", "MF-2"
        #   ", ".join(...)              one text of them: "MF-1, MF-2"
        #   ... or "no findings"        that text when there are no numbers
        #   not missing                 true when no figure was dropped
        #   for n in sorted(missing)    the dropped figures, smallest first
        #   f'{n:g}%'                   each figure the short way: "2.4%"
        #   ' and '.join(...)           " and " between: "2.4% and 3.1%"
        #   not own                     true when no number is its own
        #   ' or '.join(...)            the same for own, " or " between
        #   bool(text.strip())          True unless the text is blank
        #   part != "contested" or ...  only a contested entry needs a why
        checks = [
            (sorted(entry["findings"]) == sorted(f.number for f in findings),
             "it has to name " + (", ".join(f.number for f in findings) or "no findings")),
            (not missing, f"the text leaves out {' and '.join(f'{n:g}%' for n in sorted(missing))}"),
            (not own, f"no finding has {' or '.join(f'{n:g}' for n in sorted(own))}"),
            (bool(text.strip()) and (part != "contested" or bool(why.strip())), "a text is empty")]

        # We keep the reasons of the checks that failed; if there are any, they go under the question.
        #   bad := [...]              makes a list and names it, in the if
        #   for good, problem in ...  takes each pair apart into two names
        #   if not good               keeps the reason of a failed check
        #   if (a list)               true when the list has anything in it
        if bad := [problem for good, problem in checks if not good]:
            wrong[question] = bad

    # We return what is wrong, question by question ({} when all is right).
    return wrong


def write_entries(client, questions: dict[str, str], found: FindingsByQuestion, not_read: dict[str, str], log=quiet) -> dict[str, dict]:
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
