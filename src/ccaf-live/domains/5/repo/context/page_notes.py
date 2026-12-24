"""A long contract, read page by page with notes.

Every page gets a request of its own: the notes so far, then this page.
  - Claude says which clause matters and copies its words.
  - Code compares the words with the page and writes the page number
    down, so a note can't name the wrong page.
"""

from __future__ import annotations

import re

from agent.answers import TEXT, ask, ask_in_shape, list_of, shape
from backend import loan_contract
from context.case_facts import plain, quiet

QUESTION = "Which clauses can make this loan cost the customer more than the 60 instalments?"

CLAUSES = shape(clauses=list_of(shape(summary=TEXT, quote=TEXT, clause={"type": "integer"})))

READ_PAGE = """You read one page of a loan contract of Reedmoor Bank, a small bank. The message has the notes from the pages before, \
then the page, then a question.

Return the clauses of this page that answer the question. For each one: a summary of at most 12 words, a quote of 4 to 15 words \
copied exactly from the clause, and the clause's number. If a clause belongs to one in the notes, name that number in the \
summary. No clauses is a good answer when the page has none."""

SUM_UP = """You answer a question about a loan contract of Reedmoor Bank, a small bank, from the notes in the message. Write each clause as \
"clause 7 (page 2)", with a few words about it. The program adds what a person has to check below your text."""


def clause_text(page: str, clause: int) -> str:
    """The words of one clause of this page. '' when the clause is not on it."""
    found = re.search(rf"^{clause}\. (.*)$", page, re.MULTILINE)
    return " ".join(found[1].split()) if found else ""


class PageNotes:
    """The notes about one contract. They are all that goes from one page to the next."""

    def __init__(self, client, log=quiet):
        self.client, self.log = client, log
        self.notes: list[str] = []
        self.longest = 0  # characters in the longest request

    # We define read(): it sends one page of the contract with the notes so far, and adds a note for each clause the answer names; it returns nothing (-> None).
    def read(self, number: int) -> None:
        # loan_contract.page(number) gives the text of this page.
        page = loan_contract.page(number)

        # The message is one f-string: the notes so far (self.text()), then this page, then the QUESTION.
        message = f"NOTES SO FAR\n{self.text()}\n\n{page}\n\n{QUESTION}"

        # max() keeps in self.longest the length of the longest request sent so far.
        self.longest = max(self.longest, len(message))

        # ask_in_shape(client, READ_PAGE, message, CLAUSES) has the model return the page's clauses in fixed fields, or None if nothing usable came back.
        answer = ask_in_shape(self.client, READ_PAGE, message, CLAUSES)

        #   Good practice: have the model quote its source for each note and let code add the page or location, so a note can't name the wrong place.

        #   Bad practice: sending the whole document at once and trusting the page numbers the model writes: a note can name the wrong page, and the reader looks in the wrong place.

        # Step 7:

        # If no usable answer came back (None), we append a note that a person has to check this page, so it is never left out.
        if answer is None:
            self.notes.append(f"page {number}: NOT READ, a person has to check this page")

        # We go through each clause the model names (none when there is no answer: `if answer else []`).
        for c in answer["clauses"] if answer else []:
            # We put the quote on one line (split() and " ".join drop extra spaces), and make the summary plain(...) so it can't break the notes.
            quote, summary = " ".join(c["quote"].split()), plain(c["summary"])

            # clause_text(page, clause) is that clause's words on this page; a quote of 4 words or more must stand in them (`in` checks it is part of the text).
            if len(quote.split()) >= 4 and quote in clause_text(page, c["clause"]):
                # The page number comes from code, which knows which page it sent; the model gave only the clause.
                self.notes.append(f"page {number}, clause {c['clause']}: {summary} (\"{quote}\")")
            else:
                # A quote that isn't in its clause becomes a note for a person to check, never a fact.
                self.notes.append(f"page {number}: a person has to check \"{summary}\", its quote is not in clause {c['clause']}")

    def text(self) -> str:
        return "\n".join(self.notes) or "(none yet)"

    def answer(self) -> str:
        """The last request holds the notes and no page. Code adds the gaps, so Claude can't leave out a page that was not read."""
        answer = ask(self.client, SUM_UP, f"NOTES\n{self.text()}\n\n{QUESTION}") or "[no answer came back]"
        return "\n".join([answer, *(note for note in self.notes if "a person has to check" in note)])


def read_contract(client, log=quiet) -> tuple[str, PageNotes]:
    notes = PageNotes(client, log)
    for number in loan_contract.PAGES:
        notes.read(number)
    return notes.answer(), notes


def clauses_in(answer: str) -> list[tuple[int, int]]:
    """Every (clause, page) that an answer names as "clause 7 (page 2)"."""
    return [(int(c), int(p)) for c, p in re.findall(r"clause (\d+) \(page (\d+)\)", answer, re.IGNORECASE)]


def wrong_pages(answer: str) -> list[str]:
    """Every clause that the answer puts on a page where it doesn't stand."""
    return [f"clause {c} is on page {loan_contract.page_of(c)}, not {p}" for c, p in clauses_in(answer) if loan_contract.page_of(c) != p]
