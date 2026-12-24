"""
The support desk's five tools. They hand over what the bank's system returns, whole.

What a conversation needs of a record is decided by the program that uses the tools (context/case_facts.py). A tool never
crashes: a wrong input or a "no" of the bank comes back as an error with its reason.
"""

from __future__ import annotations

import json

from backend import bank


def tool(name: str, description: str, **fields: str) -> dict:
    """A tool whose inputs are all required texts. strict: the input always has exactly these fields."""
    return {"name": name, "description": description, "strict": True, "input_schema": {
        "type": "object", "properties": {f: {"type": "string", "description": d} for f, d in fields.items()},
        "required": [*fields], "additionalProperties": False}}


TOOLS = [
    tool("read_account", "Read one account: balance, limits, last salary. Use it for a question about the account itself.",
         account_id="For example A-3310"),
    tool("read_payment", "Read one card payment: shop, city, amount, day, and until when it can be disputed. Use it before "
         "you open a dispute, and for a question about one payment.", payment_id="For example T-7301"),
    tool("open_dispute", "Open a dispute for one card payment that the customer says is not theirs or is wrong. Only when the "
         "customer asks for it. Returns the dispute number and the day by which the customer has to send papers.",
         payment_id="For example T-7301", reason="What the customer says is wrong, in one short sentence"),
    tool("read_dispute", "Read one dispute that is already open: its status and dates.", dispute_id="For example D-501"),
    tool("read_field", "Read one single field that a look-up has left out, such as the terminal of a payment. An unknown "
         "field name returns the list of names.", record_id="An account, payment or dispute number", field="The field's name"),
]


def ok(data) -> dict:
    return {"content": [{"type": "text", "text": json.dumps(data)}], "isError": False}


def fail(why: str) -> dict:
    return {"content": [{"type": "text", "text": why}], "isError": True}


def read_result(result: dict):
    """The data in a result that is not an error."""
    return json.loads(result["content"][0]["text"])


def read_field(record_id: str, field: str) -> dict:
    kinds = {"A-": bank.read_account, "T-": bank.read_payment, "D-": bank.read_dispute}
    if record_id[:2] not in kinds:
        raise bank.BankError(f"no record {record_id} on file")
    record = kinds[record_id[:2]](record_id)
    if field not in record:
        raise bank.BankError(f"no field {field}; the fields are: {', '.join(record)}")
    return {"record": record_id, field: record[field]}


RUN = {"read_account": bank.read_account, "read_payment": bank.read_payment, "open_dispute": bank.open_dispute,
       "read_dispute": bank.read_dispute, "read_field": read_field}


def call_tool(name: str, args: dict) -> dict:
    wanted = next((t["input_schema"]["required"] for t in TOOLS if t["name"] == name), None)
    if wanted is None:
        return fail(f"there is no tool {name}")
    for field in wanted:
        if not isinstance(args.get(field), str) or not args[field].strip():
            return fail(f"{field} is missing")
    try:
        return ok(RUN[name](*(args[field].strip() for field in wanted)))
    except bank.BankError as no:
        return fail(str(no))
