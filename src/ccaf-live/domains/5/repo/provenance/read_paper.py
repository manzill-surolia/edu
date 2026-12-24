"""One paper into findings: each claim keeps its source, words and dates.

Claude finds the figure and copies its sentence.
  - Code checks the sentence against the paper.
  - Code writes down the paper's name, address and day,
    because it knows which paper it has just sent.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from agent.answers import TEXT, ask_in_shape, list_of, shape
from backend import bank
from backend.papers import PAPERS, Paper
from context.case_facts import quiet
from errors.coverage import Area
from errors.error_form import one_line
from errors.subagents import Sources

READ = """You read one paper for a market report of Reedmoor Bank, a small bank. The message has the questions of the report and the paper.

Return one finding for each question that the paper answers, and nothing for the others. An empty list is a good answer. For each one: the \
claim in one sentence; the quote, which is the sentence of the paper with the figure, copied word for word; the method, which is who or \
what was counted, in the paper's words; repeats, the name of the source if the paper takes the figure from somebody else, or null; \
measured, the last month from which the data are, as YYYY-MM, or null if the paper doesn't say; the value in percent, as the paper has \
it; and the question's key. If a paper has a range and a median, take the median."""

OR_NULL = {"type": ["string", "null"]}


def findings_shape(questions) -> dict:
    return shape(findings=list_of(shape(claim=TEXT, quote=TEXT, method=TEXT, repeats=OR_NULL, measured=OR_NULL,
                                        value={"type": "number"}, question={"type": "string", "enum": [*questions]})))


# Step 2: Have readers output structured claim-source mappings, with publication or data collection dates.
#
#   A figure that travels apart from its paper is soon a figure from nowhere, and a date inside a sentence is lost when somebody shortens it: 31% from 2021 and 58% from 2026 would look like two answers to the same question. The correct temporal interpretation needs dates in fields of their own.
#
#   Good practice: have Claude return each claim in fixed fields (claim, value, quote, month measured), and let code add the source, which it already knows.
#   Bad practice: leaving the date or source inside a sentence: the next summary shortens it away, and figures from different years look like a conflict.
#
#   So each claim travels as one Finding from the reader to the report, which downstream agents preserve through synthesis: read_paper(client, paper, questions, first, log) fills it in, with code adding source, url, publication date and the day it was read.
@dataclass(frozen=True)
class Finding:
    # number (MF-1, MF-2, ...) is how the report names a finding, so nobody has to type its source again.
    number: str
    question: str
    # claim, value, quote and method come from the reader: the quote is the paper's own sentence, the method who or what was counted.
    claim: str
    value: float
    quote: str
    method: str
    # measured is when the data are from, a field of its own beside published; repeats names the source a paper copies.
    measured: str  # YYYY-MM: when the data are from. "" if the paper doesn't say
    repeats: str  # the source from which the paper has the figure. "" if it is its own
    # source, url, published and read_on are written by code in read_paper(), which knows which paper it has just sent.
    source: str
    url: str
    published: str  # YYYY-MM-DD: when the paper came out, which can be much later
    read_on: str


def numbers(text: str) -> set[float]:
    return {float(n.replace(",", "")) for n in re.findall(r"\d+(?:,\d{3})*(?:\.\d+)?", text)}


def stands_in(quote: str, text: str) -> bool:
    """Word for word, and not cut out of the middle of a number: "3.1% a year" doesn't stand in "13.1% a year"."""
    words = one_line(quote)
    return len(words.split()) >= 4 and bool(re.search(rf"(?<![\w.,-]){re.escape(words)}(?!\w|[.,]\d)", one_line(text)))


def problems(answer: dict | None, paper: Paper, text: str) -> dict[str, list[str]]:
    """question -> what is wrong with its finding. The API guarantees the fields. Whether they are true is checked here."""
    if answer is None:
        return {"all questions": ["there was no complete answer"]}
    wrong = {}
    for f in answer["findings"]:
        measured, repeats = f["measured"], one_line(f["repeats"] or "").casefold()
        good_month = measured is None or (bool(re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", measured)) and measured[:4] in text
                                          and measured <= (paper.published or bank.today()))
        checks = [
            ([g["question"] for g in answer["findings"]].count(f["question"]) == 1, "it has more than one finding"),
            (stands_in(f["quote"], text), "the quote is not in the paper, word for word"),
            (f["value"] in numbers(f["quote"]), f"{f['value']:g} is not in the quote"),
            (f["claim"].strip() and numbers(f"{f['claim']} {f['method']}") <= numbers(text), "claim or method has a number of its own"),
            (good_month, "measured is not a month of a year that the paper names"),
            (repeats in one_line(text).casefold() and repeats != paper.name.casefold(), "repeats is not a name in the paper")]
        if bad := [problem for good, problem in checks if not good]:
            wrong[f["question"]] = bad
    return wrong


def open_paper(paper: Paper) -> tuple[str, str]:
    """(its text, why it can't be read). A table comes from the register, in the same way as for the report of errors/."""
    if not paper.table:
        return paper.text, ""
    area = Area(paper.name, paper.name)
    result = Sources(area, {}).call_tool("read_register", {"table": paper.table})
    return ("", area.gaps()[0]) if result["isError"] else (result["content"][0]["text"], "")


def named_in(quote: str, paper: Paper) -> str:
    """Another paper of the list that this quote names, or ''."""
    return next((p.name for p in PAPERS if p.name != paper.name and p.name.casefold() in quote.casefold()), "")


def read_paper(client, paper: Paper, questions: dict[str, str], first: int = 1, log=quiet) -> tuple[list[Finding], str]:
    """(findings, why the paper or a part of it was not read). ([], "") means that it answers none of the questions."""
    text, closed = open_paper(paper)
    if closed:
        return [], closed
    asked = "\n".join(f"- {key}: {question}" for key, question in questions.items())
    message = f"QUESTIONS\n{asked}\n\nPAPER: {paper.name}\n{text}"
    for _ in range(2):
        answer = ask_in_shape(client, READ, message, findings_shape(questions))
        # Step 3: Check the relevant excerpts: each quote must stand in its paper word for word, with its figure.
        #
        #   A reader can copy a sentence wrongly, or give a figure that the paper doesn't have: here the first loan quote from Market Study MS-26 is not in the paper word for word. A figure is only as good as the excerpt behind it, so the excerpt is checked against the paper itself.
        #
        #   Good practice: check in code that every quote Claude gives is in the source word for word and holds its figure; send a failing answer back once with the reason.
        #   Bad practice: trusting a quote because it looks right: Claude can misquote a source or give a figure it doesn't hold, and the report cites words nobody wrote.
        #
        #   So code looks for every quote in the paper and the figure in the quote, and an answer with a problem goes back once with the reason: problems(answer, paper, text) lists what is wrong.
        # problems(answer, paper, text) checks each finding: one per question, the quote in the paper, the value in the quote, a real month, a real name.
        wrong = problems(answer, paper, text)
        if not wrong:
            break
        # The reasons go into the next request; a finding still wrong after that is left out, and the report names the paper under NOT READ.
        reasons = "; ".join(f"{question}: {', '.join(bad)}" for question, bad in wrong.items())
        log(f"[3] {paper.name} not accepted, {reasons}")
        message += f"\n\nYour last answer was not accepted. {reasons}."

    # The source comes from the code, never from Claude.
    # If a quote names another paper of the list, the figure counts as
    # taken from there, also when Claude hasn't said so.
    found = []
    for f in (f for f in (answer or {"findings": []})["findings"] if f["question"] not in wrong):
        found.append(Finding(
            number=f"MF-{first + len(found)}", question=f["question"], claim=one_line(f["claim"]), value=f["value"], quote=one_line(f["quote"]),
            method=one_line(f["method"]), measured=f["measured"] or "", repeats=one_line(f["repeats"] or "") or named_in(f["quote"], paper),
            source=paper.name, url=paper.url, published=paper.published or bank.today(), read_on=bank.today()))
        log(f"[2] {found[-1].number} {f['question']} {f['value']:g}%, {paper.name}, {found[-1].published}")
    return found, f"no usable answer for {reasons}" if wrong else ""
