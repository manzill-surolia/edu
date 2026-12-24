"""For refine/next_message.py: what Ines and Kofi type for four jobs, and a scripted Claude that writes the code.

The scripted Claude decides from the messages it is sent. After a description it writes the guess of that round. After examples,
tests, a rule or an answer it writes code that follows them. Its first version of slug() still misses two tests, so that
the run shows what goes back. A real Claude may be right at once, or wrong in another place."""

import itertools
import re

from claude_env import reply, text, tool_use
from demo.api_code import (CACHE_WORDS, COMPANY, NO_CRASH, RECORD_BY_EXAMPLE, RECORD_WORDS, SLUG_BY_TEST, SLUG_WORDS, TAX, TAX_BY_WHO,
                           WITH_TIME, cache_from_the_answers)
from demo.kofis_day import results

WHO = {"record": "Ines", "slug": "Ines", "refund": "Kofi", "stock": "Kofi"}

# What stays the same before and after: the file, the function, and which fields the result has.
AFTER = {
    "record": "Write billing_record(customer) in src/api/billing/record.py. It takes a customer record of the shop and returns a dict for "
              "the billing program, with customer_id, name, since, phone and street.",
    "slug": "Write slug(title) in src/api/books/slug.py. It makes the address of a book's page from the title.",
    "stock": "Add a cache for the number of copies, so that the book pages get faster. Write the class StockCache in "
             "src/api/stock/cache.py. It gets load and clock: `await load(isbn)` asks the database, clock() gives the seconds. "
             "A page calls `await cache.copies(isbn)`.",
}
BEFORE = {
    "record": ("a customer record for the billing program", [
        AFTER["record"] + " Handle missing values gracefully. All dates are ISO 8601.",
        "It still fails for some records. Handle nested missing values gracefully too, and every date format.",
        "Phone numbers have to be normalized. And some dates are still wrong."]),
    "slug": ("the address of a book's page", [
        AFTER["slug"] + " It has to be clean, and good for search engines.",
        "Some addresses look strange. Please clean up the special characters."]),
    "refund": ("three bugs in the refund check, one by one", [
        "src/api/refunds/check.py crashes when customer_id is null. Add a check for null.",
        "A paid_on with a time in it is refused as bad_date. Allow it.",
        "Every refund with tax in it is refused as wrong_amount. Add the tax."]),
    "stock": ("a cache for the number of copies", [AFTER["stock"]]),
}
QUESTIONS = [
    ("Changes", "How does the number of copies change, and how often?", ["Only through our orders", "From outside too"]),
    ("Age", "How old may the number be, and is that the same everywhere?", ["The same everywhere", "It depends on the place"]),
]


def claude(messages, **request):
    said = [i for i, m in enumerate(messages) if m["role"] == "user" and isinstance(m["content"], str)][1:]  # the first one is CLAUDE.md
    task, latest, done = messages[said[0]]["content"], messages[said[-1]]["content"], results(messages[said[-1] + 1:])
    calls = itertools.count(len(done) + 1)

    def call(*wanted):
        return reply("tool_use", *(tool_use(f"toolu_{said[-1]}_{next(calls)}", name, given) for name, given in wanted))

    path = re.search(r"src/api/[\w/]+\.py", task)[0]
    if "refunds" in path:
        return repair(path, latest, done, call)
    if "AskUserQuestion" in task and not done:
        # One question for each entry of QUESTIONS; each of its options is both the label and the description.
        questions = []
        for header, question, options in QUESTIONS:
            choices = [{"description": o, "label": o} for o in options]
            questions.append({"question": question, "header": header, "options": choices, "multiSelect": False})
        return call(("AskUserQuestion", {"questions": questions}))
    if not any(name == "Write" for name, *_ in done):
        return call(("Write", {"file_path": path, "content": code_for(path, task, len(said), done)}))
    return reply("end_turn", text(f"{path} is written."))


def code_for(path: str, task: str, round_: int, done: list) -> str:
    if "record" in path:
        return RECORD_BY_EXAMPLE if "## Example" in task else RECORD_WORDS[round_ - 1]
    if "slug" in path:
        return SLUG_BY_TEST[min(round_, 2) - 1] if "assert slug" in task else SLUG_WORDS[round_ - 1]
    if not done:
        return CACHE_WORDS
    answers = done[0][2]
    page, paying = re.search(r"page, (\d+) minutes", answers), re.search(r"(\d+) seconds", answers)
    return cache_from_the_answers(int(page[1]) if page else 60, int(paying[1]) if paying else 3600, "changed(isbn)" in answers)


def repair(path: str, message: str, done: list, call):
    """One repair per bug that the message names. It knows of companies only when the message does."""
    if not done:
        return call(("Read", {"file_path": path}))
    if len(done) == 1:
        company = "company_id" in message
        edits = [COMPANY if company else NO_CRASH] if "customer_id" in message else []
        edits += WITH_TIME if "paid_on" in message else []
        edits += [TAX_BY_WHO if company else TAX] if "tax" in message else []
        return call(*(("Edit", {"file_path": path, "old_string": old, "new_string": new}) for old, new in edits))
    return reply("end_turn", text("It is repaired."))


SCRIPT = itertools.repeat(claude)
