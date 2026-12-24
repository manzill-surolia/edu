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

    def read(self, number: int) -> None:
        page = loan_contract.page(number)
        message = f"NOTES SO FAR\n{self.text()}\n\n{page}\n\n{QUESTION}"
        self.longest = max(self.longest, len(message))
        answer = ask_in_shape(self.client, READ_PAGE, message, CLAUSES)
        # Step 7: Keep source locations in structured outputs: note a clause only when its quote is on this page.
        #
        #   With all six pages of the loan contract in one request, clauses get named with the wrong page: clause 13 "on page 1", though it stands on page 3. Read through a sliding window instead, one page per request plus the notes so far, each note must carry where it came from, so that the summary at the end is an accurate downstream synthesis.
        #
        #   Good practice: have Claude quote its source for each note and let code add the page or location, so a note can't name the wrong place.
        #   Bad practice: sending the whole document at once and trusting the page numbers Claude writes: a note can name the wrong page, and the reader looks in the wrong place.
        #
        #   So Claude returns each clause in the CLAUSES shape (summary, quote, clause number), and code checks the quote and adds the page number itself: PageNotes.read(number) writes one note for each clause of the page.
        # No usable answer: the page is noted as NOT READ, so the final answer tells a person to check it.
        if answer is None:
            self.notes.append(f"page {number}: NOT READ, a person has to check this page")
        # Each clause Claude names: its quote on one line, its summary made plain(...) so it can't break the notes.
        for c in answer["clauses"] if answer else []:
            quote, summary = " ".join(c["quote"].split()), plain(c["summary"])
            # clause_text(page, clause) is that clause's words on this page; a quote of 4 words or more must stand in them.
            if len(quote.split()) >= 4 and quote in clause_text(page, c["clause"]):
                # The page number comes from code, which knows which page it sent; Claude gave only the clause.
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
