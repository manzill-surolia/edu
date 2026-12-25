"""The report as it was: a claim and a number from each paper, no source.

It runs with scripted replies only. The papers are the same as today.
  - What differs is what goes from one step to the next.
  - The readers hand over no source.
  - The report's data have no date.
"""

from __future__ import annotations

import json

from agent.answers import TEXT, ask_in_shape, list_of, shape
from backend.papers import Paper
from provenance.read_paper import open_paper

OLD_READ = """You read one paper for a market report of Reedmoor Bank, a small bank. Return a claim and its figure for each question that \
the paper answers."""
OLD_SYNTHESIS = """You write a market report for Reedmoor Bank, a small bank, from the claims in the message. Return a short text, and the \
figures for the planning table."""
FIGURE = {"value": {"type": "number"}, "question": TEXT}


# old_report(): the report as it was, from bare claims and numbers.
#   def old_report(...)        makes a function with this name
#   client                     the connection to the model
#   papers: list[Paper]        input: the papers to read, in a list
#   questions: dict[str, str]  input: each question's key -> its text
#   log                        input: the function that prints a log line
#   -> dict                    returns the report, a dict: its "text", and
#                              its "figures", each a value and a question
def old_report(client, papers: list[Paper], questions: dict[str, str], log) -> dict:
    # We start with an empty list: it will hold the claims of all the papers.
    everything = []

    # We go through the papers one at a time.
    for paper in papers:
        # open_paper(paper) gives the paper's text, and why it can't be read.
        #   text, closed = ...  fills two names at once, in this order
        #   closed              the reason; "" when the paper can be read
        text, closed = open_paper(paper)

        # If the paper can't be read, continue skips it: we go on with the next paper.
        if closed:
            continue

        # We write the dict of questions as JSON text with json.dumps().
        questions_as_json = json.dumps(questions)

        # We build the message with one f-string: the questions, an empty line, then the paper's text.
        message = f"{questions_as_json}\n\n{text}"

        # We make claim_shape, the shape of one claim: an object with the claim and FIGURE's fields.
        #   claim=TEXT  the claim, as a text
        #   **FIGURE    adds FIGURE's two fields: value, question
        claim_shape = shape(claim=TEXT, **FIGURE)

        # We make answer_shape, the answer's shape: one field, findings, a list of such claims.
        #   list_of(claim_shape)  a list of claims, each with these fields
        #   shape(findings=...)   an object with that one field
        answer_shape = shape(findings=list_of(claim_shape))

        # We make one call to the model for this paper with ask_in_shape(): its claims in a fixed shape, or None.
        #   OLD_READ  the instructions: a claim and its figure
        answer = ask_in_shape(client, OLD_READ, message, answer_shape)

        #   Good practice: keep each claim tied to its source and date through every summary step, because the model can't name a source it was never given.

        #   Bad practice: pooling bare numbers without their sources, as old_synthesis.py does: the report can invent an average and mistake old figures for a conflict.

        # Step 1:

        # If the model answered, we add this paper's claims to the one list; no field says which paper they are from, or which date.
        #   answer["findings"]  the list of claims in the model's answer
        #   everything += ...   adds its items at the end of everything
        if answer:
            everything += answer["findings"]

    # We go through the questions, to log each one's figures as the synthesis gets them: numbers, with no source and no date.
    for question in questions:
        # We start an empty list for the figures of this question, as texts: ["3.1%", "2.4%", "3.1%"].
        figures = []

        # We go through all the claims.
        for f in everything:
            # If the claim is about this question, we add its figure as a text to figures.
            #   f"{f['value']:g}%"  the figure, then a % sign: "3.1%"
            #   :g                  the short way: 31.0 is written 31
            if f["question"] == question:
                figures.append(f"{f['value']:g}%")

        # We log the question and its figures: "[1] savings_rate: 3.1%, 2.4%, 3.1%".
        #   ', '.join(figures)  the figures as one text, ", " between them
        #   ... or 'nothing'    'nothing' when the question has no figure
        log(f"[1] {question}: {', '.join(figures) or 'nothing'}")

    # We make figure_shape, the shape of one figure.
    #   **FIGURE  passes FIGURE's two fields: value, question
    figure_shape = shape(**FIGURE)

    # We make report, the shape of the report: a text, and the figures for the planning table.
    #   shape(text=TEXT, figures=...)  an object with these two fields
    #   list_of(figure_shape)          a list of figures of that shape
    report = shape(text=TEXT, figures=list_of(figure_shape))

    # One call writes the report from the pile of claims; it can't name a source that it never got.
    #   OLD_SYNTHESIS             the instructions for the report
    #   json.dumps(everything)    the whole message: all claims as JSON text
    #   report                    the shape made above
    #   ... or {"text": "", ...}  an empty report when the answer is None
    return ask_in_shape(client, OLD_SYNTHESIS, json.dumps(everything), report) or {"text": "", "figures": []}
