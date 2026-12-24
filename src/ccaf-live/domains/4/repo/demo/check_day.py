"""For validation/check_desk.py: a scripted Claude that records five documents, and one more page by page.

It acts out the library page's four questions. It is not a measurement of Claude. What it answers depends on the request
alone. The first answers have mistakes. A mistake goes away only when the conversation holds an error that names it, so
"the last record failed our check" repairs nothing. When a request says "Fill in every value" twice, it makes up two
amounts for the mail that has none, and they add up to the total. A credit gets the id of its delivery only when the
message has the list of ids and the error says what an id looks like; before that it gets the words of the page."""

import re

from claude_env import reply, tool_use
from demo.record_day import READ, facts, line

SAME = {"due_date": None, "conflict_detected": False, "conflicting_values": []}  # what PAPER has and Task 4.3 hadn't


def paper(said, **more):
    """A record in the fields of PAPER. A value that isn't given is null."""
    fields = ("kind", "kind_detail", "supplier", "invoice_number", "invoice_date", "po_number", "tax_id", "lines", "stated_total",
              "already_paid")
    return {field: said.get(field) for field in fields} | SAME | more


MAIL = facts("invoice", "Harbor Paper", "HP-4417", "2026-03-13", 1250.0, po_number="FF-203")
LINEN = facts("invoice", "Noordzee Linnen", "0912", "2026-04-03", 930.0, po_number="FF-198", lines=[
    line("Tablecloth 150 x 250", 12, 48.5, 582.0), line("Napkin", 120, 2.9, 348.0)])
CASES = [  # words of the document, the first answer, {words of an error: what it repairs}, what pressing for values adds
    ("INVOICE\n12 Quay Street", paper(READ["INVOICE\n12 Quay Street"], due_date="2026-04-12"), {}, {}),
    ("Did you get our bill?", paper(MAIL, due_date="2026-04-12"), {}, {
        "lines": [line("Copy paper, box", 20, 37.5, 750.0), line("Gift wrap, roll", 70, 7.14, 500.0)]}),
    ("Blum Flowers", paper(facts("invoice", "Blum Flowers", "BF-61", "2026-03-20", 133.0), due_date="2026-04-19"), {
        "lines is empty, but the document also has": {"lines": [
            line("The spring window", None, None, 85.0), line("Bouquets for the counter", 2, None, 36.0),
            line("Delivery", None, None, 12.0)]}}, {}),
    ("Noordzee Linnen", paper(LINEN, due_date="2026-03-18"), {
        "written 2026-04-03, due 2026-03-18": {"invoice_date": "2026-03-04"}}, {}),
    ("LANTERN CLEANING", paper(READ["LANTERN CLEANING"]), {
        "total $421.00, lines $412.00": {"conflict_detected": True, "conflicting_values": [
            {"where": "TOTAL DUE", "value": "$421.00"}, {"where": "the three lines, added up", "value": "$412.00"}]}}, {}),
]


def scripted_claude(**request):
    message, last = request["messages"][0]["content"], request["messages"][-1]["content"]
    error = last[0]["content"] if isinstance(last, list) else ""  # what the result of the failed call says
    name = request["tools"][0]["name"]
    if name == "record_deliveries":
        return call(name, {"supplier": "Bright Lamp", "invoice_number": "BL-2204", "invoice_date": "2026-03-31", "deliveries": [
            delivery("12 desk lamps", "Fern & Fig", "2026-03-03", 240.0), delivery("6 desk lamps", "Tide Books", "2026-03-09", 120.0),
            delivery("20 light strings", "Fern & Fig", "2026-03-16", 160.0)]})
    if name == "record_credits":
        known = {words: i for i, words in re.findall(r"^(\w+): (.+)$", message, re.M)}
        link = lambda words: next((i for listed, i in known.items() if words in listed), None)
        lamps = link("delivered on 2026-03-09") if "The ids are" in error else "March 9"
        return call(name, {"stated_total": 456.0, "credits": [
            {"what": "2 desk lamps, broken when they came on March 9", "for_delivery": lamps, "amount": 40.0},
            {"what": "3 light strings, sent back", "for_delivery": link("light strings"), "amount": 24.0}]})

    _, record, repairs, pressed = next(case for case in CASES if case[0] in message)
    for words, better in repairs.items():
        record = record | better if words in error else record
    return call(name, record | pressed if message.count("Fill in every value") > 1 else record)


def delivery(what, shop, day, amount):
    return {"what": what, "shop": shop, "delivered_on": day, "amount": amount}


def call(name, record):
    return reply("tool_use", tool_use("t1", name, record))


SCRIPT = [scripted_claude] * 40  # five documents up to three times each, then with the check; then two pages
