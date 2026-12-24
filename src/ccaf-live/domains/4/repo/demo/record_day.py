"""For extraction/record_desk.py: a scripted Claude that records five documents.

It acts out the library page's four case studies. It is not a measurement of Claude. What it answers depends on the request
alone. Without a tool it writes JSON as text, and three of the five texts can't be used. With a tool it fills in the fields
that the schema has: a value that the document lacks is null where the schema allows null, else the word in MADE_UP. A kind
that the enum lacks is "other" where the enum has it, else "invoice". So if you close a field in extraction/tools.py, or take
"other" out of the enum, the mistake is back in the next run. The receipt gets an answer in words first, when there are two
tools: that shows what the code does then. A forced tool_choice gets the named tool; sent to a model that refuses it, the
request fails as it does at the API."""

import json

from claude_env import reply, text, tool_use
from extraction.request import NO_FORCING


def line(what, quantity, price, amount):
    return {"what": what, "quantity": quantity, "price": price, "amount": amount}


def facts(kind, supplier, number, date, total, lines=(), **more):
    return {"kind": kind, "supplier": supplier, "invoice_number": number, "invoice_date": date, "total": total, "stated_total": total,
            "lines": list(lines), "merchant": supplier, "receipt_number": number, "receipt_date": date, **more}


READ = {  # words of the document -> what it says. A value that isn't here is not in the document
    "INVOICE\n12 Quay Street": facts("invoice", "Harbor Paper", "HP-4417", "2026-03-13", 1250.0, po_number="FF-203", lines=[
        line("Copy paper, box", 20, 38.0, 760.0), line("Gift wrap, roll", 70, 7.0, 490.0)]),
    "LANTERN CLEANING": facts("invoice", "Lantern Cleaning", "LC-310", "2026-03-18", 421.0, tax_id="00-7731042", lines=[
        line("Shop windows, inside and out", 2, 96.0, 192.0), line("Floor, cleaned and waxed", None, None, 188.0),
        line("Soap and cloths", None, None, 32.0)]),
    "Quick Courier": facts("invoice", "Quick Courier", "77", "2026-03-17", 60.0, already_paid=20.0, lines=[
        line("Parcels", 4, 15.0, 60.0)]),
    "CORNER HARDWARE": facts("receipt", "Corner Hardware", "5521", "2026-03-16", 37.45, paid_with="VISA"),
    "STATEMENT OF ACCOUNT": facts("statement of account", "Harbor Paper", "ST-03", "2026-03-31", 1250.0, lines=[
        line("HP-4417", None, None, 1250.0)]),
}
MADE_UP = {  # what stands in a field that must hold a text although the document has none
    "HP-4417": {"tax_id": "N/A"}, "LC-310": {"po_number": "PO-310"}, "77": {"po_number": "77", "tax_id": "unknown"},
    "5521": {"po_number": "5521", "tax_id": "N/A"}, "ST-03": {"po_number": "HP-4417", "tax_id": "N/A"},
}
IN_WORDS = {  # what becomes of the JSON when nothing holds it to a form
    "LC-310": lambda answer: f"Here is the record of the invoice:\n{answer}",
    "77": lambda answer: answer.replace("60.0", '"$60.00"'),
    "5521": lambda answer: answer.replace('", "total"', '" "total"'),
}


def scripted_claude(**request):
    message = request["messages"][-1]["content"]
    said = next(found for words, found in READ.items() if words in message)
    number = said["invoice_number"]

    if "tools" not in request:
        answer = json.dumps({field: said[field] for field in ("supplier", "invoice_number", "invoice_date", "total")})
        return reply("end_turn", text(IN_WORDS.get(number, str)(answer)))

    tools = {tool["name"]: tool["input_schema"]["properties"] for tool in request["tools"]}
    choice = request.get("tool_choice", {"type": "auto"})
    if choice["type"] in ("any", "tool") and request["model"].startswith(NO_FORCING):
        raise RuntimeError(f"400: {request['model']} does not take a forced tool_choice")  # as the API answers
    name = "record_receipt" if said["kind"] == "receipt" and "record_receipt" in tools else next(iter(tools))
    name = choice["name"] if choice["type"] == "tool" else name
    if name == "record_receipt" and "whole answer must be one tool call" not in message:
        return reply("end_turn", text("This is a receipt from Corner Hardware. The shop has paid it already."))
    return reply("tool_use", tool_use("t1", name, fill_in(tools[name], said, MADE_UP[number])))


def fill_in(fields, said, made_up):
    """The input of the call, as far as this schema lets the truth through."""
    record = {field: said.get(field) for field in fields}
    if "kind" in fields and said["kind"] not in fields["kind"]["enum"]:
        record["kind"] = "other" if "other" in fields["kind"]["enum"] else "invoice"
        if "kind_detail" in fields:
            record["kind_detail"] = said["kind"]
    allows_null = lambda field: "null" in json.dumps(field.get("anyOf") or field["type"])
    return {name: made_up.get(name, "none") if value is None and not allows_null(fields[name]) else value for name, value in record.items()}


SCRIPT = [scripted_claude] * 30  # 26 asked: five documents in words, with one closed tool, with two, their heads, the rest
