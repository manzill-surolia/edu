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


# Names for the types below, from the inside out.
# One clause and the page an answer puts it on: (7, 2)
ClausePage = tuple[int, int]

# Several of them, in a list: [(7, 2), (13, 3)]
ClausePages = list[ClausePage]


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

    # read(): sends one page of the contract with the notes so far, and adds a note for each clause the answer names.
    #   def read(...)  makes a function with this name
    #   self           the PageNotes object it works on
    #   number: int    input: the page's number, 1 to 6
    #   -> None        returns nothing: it adds to self.notes
    def read(self, number: int) -> None:
        # loan_contract.page(number) gives the text of this page.
        page = loan_contract.page(number)

        # The message: the notes so far, then this page, then the question.
        #   f"..."         a text; each { } is filled with a value
        #   {self.text()}  the notes so far, one per line, or "(none yet)"
        #   \n\n           two line breaks: an empty line between the parts
        #   {page}         the text of this page
        #   {QUESTION}     the same question with every page
        message = f"NOTES SO FAR\n{self.text()}\n\n{page}\n\n{QUESTION}"

        # max() keeps in self.longest the length of the longest request sent so far.
        #   len(message)            how many characters this request has
        #   max(self.longest, ...)  the larger of the two numbers
        self.longest = max(self.longest, len(message))

        # ask_in_shape(client, READ_PAGE, message, CLAUSES) has the model return the page's clauses in fixed fields, or None if nothing usable came back.
        answer = ask_in_shape(self.client, READ_PAGE, message, CLAUSES)

        #   Good practice: have the model quote its source for each note and let code add the page or location, so a note can't name the wrong place.

        #   Bad practice: sending the whole document at once and trusting the page numbers the model writes: a note can name the wrong page, and the reader looks in the wrong place.

        # Step 7:

        # If no usable answer came back (None), we append a note that a person has to check this page, so it is never left out.
        if answer is None:
            self.notes.append(f"page {number}: NOT READ, a person has to check this page")

        # If there is an answer, clauses is its list of the clauses that the model names on this page (answer["clauses"]).
        if answer:
            clauses = answer["clauses"]
        else:
            # If there is no usable answer, clauses is an empty list: there is nothing to go through.
            clauses = []

        # We go through the clauses one by one; c is each clause in turn, a dict.
        for c in clauses:
            # We take the words of the quote as a list with split(), which drops its line breaks and extra spaces.
            quote_words = c["quote"].split()

            # We put the words together on one line with " ".join(), one space between them.
            quote = " ".join(quote_words)

            # We make the summary one line without < and > with plain(), so it can't break the notes.
            summary = plain(c["summary"])

            # A quote counts only with 4 words or more, and only if it stands in its clause on this page.
            #   len(quote.split()) >= 4  the quote has 4 words or more
            #   clause_text(page, ...)   that clause's words on this page
            #   quote in ...             true when the quote is part of them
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


def clauses_in(answer: str) -> ClausePages:
    """Every (clause, page) that an answer names as "clause 7 (page 2)"."""
    return [(int(c), int(p)) for c, p in re.findall(r"clause (\d+) \(page (\d+)\)", answer, re.IGNORECASE)]


def wrong_pages(answer: str) -> list[str]:
    """Every clause that the answer puts on a page where it doesn't stand."""
    return [f"clause {c} is on page {loan_contract.page_of(c)}, not {p}" for c, p in clauses_in(answer) if loan_contract.page_of(c) != p]
