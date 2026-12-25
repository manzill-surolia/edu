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


#   Good practice: have the model return each claim in fixed fields (claim, value, quote, month measured), and let code add the source, which it already knows.

#   Bad practice: leaving the date or source inside a sentence: the next summary shortens it away, and figures from different years look like a conflict.

# Step 2:

# Finding: one figure from one paper, with its words, its dates and its source.
#   @dataclass(frozen=True)  builds the class from the fields listed below;
#                            frozen: a finding can't be changed once made
#   class Finding            makes a new type with this name
@dataclass(frozen=True)
class Finding:
    # number is how the report names a finding, "MF-1", "MF-2", so nobody has to type its source again.
    number: str

    # question is the key of the question that the figure answers, such as "savings_rate".
    question: str

    # claim is what the paper says, in one sentence; claim, value, quote and method come from the reader.
    claim: str

    # value is the figure itself, in percent, as the paper has it: 3.1.
    value: float

    # quote is the paper's own sentence with the figure, copied word for word.
    quote: str

    # method is who or what was counted, in the paper's words.
    method: str

    # measured is when the data are from, as YYYY-MM, a field of its own beside published; "" if the paper doesn't say.
    measured: str

    # repeats names the source from which the paper has the figure; "" if the figure is its own.
    repeats: str

    # source is the paper's name; source, url, published and read_on are written by code in read_paper(), which knows which paper it has just sent.
    source: str

    # url is the paper's address on the web.
    url: str

    # published is the day the paper came out, as YYYY-MM-DD, which can be much later than its data.
    published: str

    # read_on is the day on which the paper was read.
    read_on: str


# Names for the types below, from the inside out.
# Several findings, in a list.
Findings = list[Finding]

# What is wrong with one finding: the reasons, each a short text.
Reasons = list[str]

# Each question -> what is wrong with its finding: {"loan_cost": [reason]}
Problems = dict[str, Reasons]


def numbers(text: str) -> set[float]:
    return {float(n.replace(",", "")) for n in re.findall(r"\d+(?:,\d{3})*(?:\.\d+)?", text)}


def stands_in(quote: str, text: str) -> bool:
    """Word for word, and not cut out of the middle of a number: "3.1% a year" doesn't stand in "13.1% a year"."""
    words = one_line(quote)
    return len(words.split()) >= 4 and bool(re.search(rf"(?<![\w.,-]){re.escape(words)}(?!\w|[.,]\d)", one_line(text)))


def problems(answer: dict | None, paper: Paper, text: str) -> Problems:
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


# read_paper(): turns one paper into findings; code adds each one's source.
#   def read_paper(...)        makes a function with this name
#   client                     the connection to the model
#   paper: Paper               input: one paper: name, address, day, text
#   questions: dict[str, str]  input: each question's key -> its text
#   first: int = 1             input: the number for the first finding: 1
#                              gives "MF-1"; 1 if the caller gives none
#   log=quiet                  input: the function that prints a log line;
#                              quiet, which prints nothing, if none is given
#   -> tuple[Findings, str]    returns two values: the findings, and why the
#                              paper or a part of it was not read; ([], "")
#                              when it answers none of the questions
def read_paper(client, paper: Paper, questions: dict[str, str], first: int = 1, log=quiet) -> tuple[Findings, str]:
    # open_paper(paper) gives the paper's text, and why it can't be read ('' when it can).
    #   text, closed = ...  fills two names at once, in this order
    text, closed = open_paper(paper)

    # If the paper can't be read, we return no findings and the reason.
    #   return [], closed  hands back two values: an empty list, the reason
    if closed:
        return [], closed

    # We list the questions one per line, each with its key.
    #   questions.items()         pairs: a question's key and its text
    #   for key, question in ...  takes each pair apart into two names
    #   f"- {key}: {question}"    one line: "- loan_cost: What does ...?"
    #   "\n".join(...)            puts a line break between the lines
    asked = "\n".join(f"- {key}: {question}" for key, question in questions.items())

    # The message is one f-string: the questions, then the paper's name and text.
    message = f"QUESTIONS\n{asked}\n\nPAPER: {paper.name}\n{text}"

    # The reader gets two tries at most (`_` because the count itself is not needed).
    for _ in range(2):
        # ask_in_shape() makes one call: the model returns its findings in fixed fields (claim, quote, value, measured, ...), or None.
        #   READ                       the instructions for reading a paper
        #   message                    the questions, then the paper
        #   findings_shape(questions)  the shape that the answer must have
        answer = ask_in_shape(client, READ, message, findings_shape(questions))

        #   Good practice: check in code that every quote the model gives is in the source word for word and holds its figure; send a failing answer back once with the reason.

        #   Bad practice: trusting a quote because it looks right: the model can misquote a source or give a figure it doesn't hold, and the report cites words nobody wrote.

        # Step 3:

        # problems(answer, paper, text) checks each finding against the paper: one per question, the quote word for word, the value in the quote, the month; it returns question -> what is wrong.
        wrong = problems(answer, paper, text)

        # If nothing is wrong, we stop trying (break).
        if not wrong:
            break

        # The reasons, as one text for the next request; a finding still wrong after that is left out, and the report names the paper under NOT READ.
        #   wrong.items()             pairs: a question and its reasons
        #   for question, bad in ...  takes each pair apart into two names
        #   ', '.join(bad)            its reasons as one text: "a, b"
        #   f"{question}: {...}"      the question's key in front of them
        #   "; ".join(...)            puts "; " between the questions
        reasons = "; ".join(f"{question}: {', '.join(bad)}" for question, bad in wrong.items())

        # We log that the answer was not accepted, and why.
        log(f"[3] {paper.name} not accepted, {reasons}")

        # We add the reasons at the end of the message (+=) for the next try.
        message += f"\n\nYour last answer was not accepted. {reasons}."

    # We start with an empty list of findings.
    found = []

    # We name the model's answer answered; without one (None), answered is a dict with no findings (`or` gives the second value when the first is None).
    answered = answer or {"findings": []}

    # We go through each finding of the answer.
    for f in answered["findings"]:
        # If the finding's question is still in wrong after the second try, we leave the finding out (continue): the report names the paper under NOT READ instead.
        if f["question"] in wrong:
            continue

        # We number the finding on from first with an f-string: "MF-1", then "MF-2".
        number = f"MF-{first + len(found)}"

        # We put the model's claim on one line of text with one_line().
        claim = one_line(f["claim"])

        # We put the quote on one line of text too, with one_line().
        quote = one_line(f["quote"])

        # We put the method, who or what was counted, on one line with one_line().
        method = one_line(f["method"])

        # We take the month of the data, as YYYY-MM, or "" when the model gave null (`or` gives "" when the value is None).
        measured = f["measured"] or ""

        # We take the source the paper repeats, as the model named it, on one line with one_line(); "" when the model gave null.
        repeats = one_line(f["repeats"] or "")

        # If the model named no source, we ask named_in() for another listed paper named in the quote ('' when there is none).
        if not repeats:
            repeats = named_in(f["quote"], paper)

        # We take the paper's day, or today if it has none (`or` gives the second value); code writes it, never the model.
        published = paper.published or bank.today()

        # We make a new Finding, field by field; its source comes from the code, never from the model: the name, address and day of the paper that was just sent.
        #   Finding(number=..., ...)   a new Finding, field by field
        #   f["question"], f["value"]  read from the model's answer
        #   source=paper.name          written by code: the paper's name,
        #                              and url=paper.url, its address
        #   read_on=bank.today()       the day on which it is read
        finding = Finding(
            number=number, question=f["question"], claim=claim, value=f["value"], quote=quote,
            method=method, measured=measured, repeats=repeats,
            source=paper.name, url=paper.url, published=published, read_on=bank.today())

        # We add the Finding at the end of found (append).
        found.append(finding)

        # We log the new finding: "[2] MF-1 savings_rate 3.1%, Rate Portal Index, 2026-04-02".
        #   found[-1]       the last item of found: the Finding just added
        #   {f['value']:g}  the figure the short way: 31.0 is written 31
        log(f"[2] {found[-1].number} {f['question']} {f['value']:g}%, {paper.name}, {found[-1].published}")

    # If some findings stayed wrong, we return the findings and the reason, which names the questions.
    #   return found, ...  hands back two values at once
    if wrong:
        return found, f"no usable answer for {reasons}"

    # Otherwise all were accepted: we return the findings and ''.
    return found, ""
