"""
The pretend systems of Quillgate Books: the developers, the standards they agreed on, a log of their sessions, tickets,
and what somebody knows about the refunds and the stock.

STANDARDS is what the team decided, not where it is written down. The programs compare it with the files that a
session of Claude Code really loads. So a standard that sits in the wrong file shows up as missing.
"""

from __future__ import annotations

import re

from claude_code.globs import matches_any, outside, project_path

DEVELOPERS = {
    "nadia": {"name": "Nadia", "works_on": "the web pages (React)", "joined": "2021"},
    "tomas": {"name": "Tomas", "works_on": "the web pages (React)", "joined": "2023"},
    "ines": {"name": "Ines", "works_on": "the API (Python)", "joined": "2022"},
    "kofi": {"name": "Kofi", "works_on": "the API (Python)", "joined": "2024"},
    "mila": {"name": "Mila", "works_on": "the database", "joined": "2022"},
    "sam": {"name": "Sam", "works_on": "a bit of everything", "joined": "today"},
}

EVERY_FILE = ["**/*"]
APP = ["src/**/*"]
PAGES = ["src/**/*.tsx"]  # components, and their tests too
WEB_TESTS = ["**/*.test.ts", "**/*.test.tsx"]
API = ["src/api/**/*.py"]
DATABASE = ["src/database/**/*"]
MACHINES = ["infra/**/*.tf", "infra/**/*.tfvars"]

# The text of each standard, as one line of a file has to say it, and the files it holds for.
STANDARDS = [
    {"text": "Write a test for every public function and component.", "files": EVERY_FILE},
    {"text": "Never swallow an error: handle it or raise it.", "files": EVERY_FILE},
    {"text": "One change per commit, with its tests in the same commit.", "files": EVERY_FILE},
    {"text": "An error says what kind it is, what was tried and what to do next.", "files": APP},
    {"text": "Components are functions with hooks, never classes.", "files": PAGES},
    {"text": "Every component has an interface for its props.", "files": PAGES},
    {"text": "A component calls the API through `src/shared/`, never with `fetch`.", "files": PAGES},
    {"text": "Put every `jest.mock()` at the top of the test file.", "files": WEB_TESTS},
    {"text": "Test what a customer sees and does, not a component's state.", "files": WEB_TESTS},
    {"text": "Find elements by role or text, not by test id.", "files": WEB_TESTS},
    {"text": "Handlers are async, and nothing in them blocks.", "files": API},
    {"text": "Pass repositories and clients in as arguments.", "files": API},
    {"text": "Return an `ErrorReply` for an expected error.", "files": API},
    {"text": "Test the error paths too, with pytest.", "files": API},
    {"text": "Every query is in a repository class, never in a handler.", "files": API + DATABASE},
    {"text": "Changes that belong together run in one transaction.", "files": DATABASE},
    {"text": "Every migration has a way back. Try it before you commit.", "files": DATABASE},
    {"text": "What differs between staging and production is a variable, not a fixed value.", "files": MACHINES},
    {"text": "Every variable has a type and a description.", "files": MACHINES},
    {"text": "A resource that holds the shop's data has `prevent_destroy = true`.", "files": MACHINES},
]

# This week's tickets for the web pages. `in` or `imports` says where to look in the code: a folder, a file, or a package.
# `ways` are the ways to do it that somebody has named, and nobody has chosen one. `tried` is what happened before.
TICKETS = {
    "QB-251": {
        "title": "The checkout crashes without a delivery day",
        "text": "RangeError: Invalid time value at deliveryText (src/checkout/DeliveryDay.tsx). A customer may leave the day "
                "empty. The line for the summary is then: As soon as possible.",
        "in": "src/checkout/DeliveryDay.tsx", "ways": [], "tried": ""},
    "QB-252": {
        "title": "Make each check of the payment testable alone",
        "text": "The checks in src/checkout/payment/ share one state. After an American Express card, the shop asks for a "
                "postcode with every other card too. For the customer nothing else may change.",
        "in": "src/checkout/payment/*", "ways": ["give results back", "one class with the state", "one reducer"],
        "tried": "gift cards stopped working, twice"},
    "QB-253": {
        "title": "Move from moment to date-fns",
        "text": "moment gets no new features any more. Dates and times on the pages must stay exactly as they are.",
        "imports": "moment", "ways": ["every file for itself", "the wrapper first"], "tried": ""},
    "QB-254": {
        "title": "Write the missing tests for the old sign-in",
        "text": "The code in src/signin/ is older than the team's standards, and nobody who wrote it is still here. Find out "
                "what it does and which functions have no test. Start with the ones that do the most harm when they are wrong.",
        "in": "src/signin/*", "ways": [], "tried": ""},
}

# Three reports about src/api/refunds/check.py. `seen` is what somebody saw, `rule` is what should hold.
REFUND_BUGS = {
    "QB-261": {"seen": "The check crashes when customer_id is null.",
               "rule": "customer_id is null when a company asks: then company_id is set. With neither of the two it is no_customer."},
    "QB-262": {"seen": "A paid_on with a time in it is refused as bad_date.",
               "rule": "paid_on is a day, or a day with a time and a time zone, in ISO 8601. After today is still bad_date."},
    "QB-263": {"seen": "Every refund with tax in it is refused as wrong_amount.",
               "rule": "The amount is net plus tax_rate, rounded to the cent. With a company_id there is no tax."},
}

# What Kofi knows about the number of copies. The code doesn't say it, and he hasn't said it either. `asked` are the words
# of a question that bring it up.
STOCK_FACTS = [
    {"asked": r"chang|updat|written|event|webhook|how often|frequen",
     "text": "The warehouse tells our webhook, about every 5 minutes. The webhook will call changed(isbn), and from then on the old "
             "number must be gone. Orders change it too, and tell nobody."},
    {"asked": r"\b(old|older|stale|staleness|fresh|freshness|wrong|delay|long|ttl|expir\w*|where|used|pay\w*|pages?)\b",
     "text": "On a book page, 10 minutes. When a customer pays, 30 seconds: last December we sold 60 copies that weren't there. The "
             "payment will call copies(isbn, paying=True)."},
]

# What the sessions loaded: one entry per file, with the fields an InstructionsLoaded hook gets, and who it was.
LOADED: list[dict] = []


def developer(who: str) -> dict:
    """An unknown name is an error. Without this check it would look like a developer with an empty home folder."""
    if who not in DEVELOPERS:
        raise ValueError(f"no developer called {who!r}. There are {', '.join(DEVELOPERS)}")
    return DEVELOPERS[who]


def ticket(number: str) -> dict:
    if number not in TICKETS:
        raise ValueError(f"no ticket {number!r}. There are {', '.join(TICKETS)}")
    return {"id": number, **TICKETS[number]}


def known_about(question: str) -> str:
    """What Kofi answers. What the question doesn't touch stays unsaid, as in a real conversation."""
    if not isinstance(question, str) or not question.strip():
        raise ValueError(f"this needs a question, not {question!r}")
    facts = [fact["text"] for fact in STOCK_FACTS if re.search(fact["asked"], question, re.I)]
    return " ".join(facts) or "Nobody has decided that. Choose, and tell me what you chose."


def standards_for(path: str) -> list[str]:
    """What the team agreed on for this file. It says nothing about files of another project."""
    path = project_path(path)
    if outside(path):
        raise ValueError(f"{path} is not in this project")
    return [s["text"] for s in STANDARDS if matches_any(s["files"], path)]


def record(who: str):
    """The hook that one developer's session calls for every instruction file it loads."""
    developer(who)
    return lambda event: LOADED.append({"who": who, **event})


def reset() -> None:
    """Start with an empty log. Everything else never changes in a run."""
    LOADED.clear()
