"""
The extraction call that pages S6.2 to S6.6 share: one tool, one request, one way to read the reply.

S6.1 explains the call and its checks. S6.2 explains why the fields allow null, "other" and "unclear".
"""

from __future__ import annotations

from claude_env import MODEL

SYSTEM = ("You extract purchase documents for an accounts payable team. Copy what the document says; never guess, "
          "and never correct its arithmetic. Dates are YYYY-MM-DD. Record the document by calling the tool once.")

TEXT = {"type": "string"}
TEXT_OR_NULL, NUMBER_OR_NULL = {"type": ["string", "null"]}, {"type": ["number", "null"]}


def obj(**fields: dict) -> dict:
    """An object schema in the form strict mode needs: every key required, no extra keys."""
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


def make_tool(name: str, description: str, **fields: dict) -> dict:
    return {"name": name, "description": description, "strict": True, "input_schema": obj(**fields)}


FIELDS = {
    "doc_type": {"type": "string", "enum": ["invoice", "receipt", "credit_note", "other"]},
    "doc_type_detail": TEXT_OR_NULL | {"description": "What it is, when doc_type is other. Else null."},
    "vendor": TEXT,
    "document_number": TEXT_OR_NULL | {"description": "Invoice or receipt number. null if none is printed."},
    "issue_date": TEXT_OR_NULL,
    "due_date": TEXT_OR_NULL | {"description": "Date payment is due. null if the document gives none."},
    "po_number": TEXT_OR_NULL | {"description": "Purchase order number. null if none is printed."},
    "currency": {"type": "string", "enum": ["GBP", "EUR", "USD", "unclear"],
                 "description": "unclear when the document doesn't settle it, such as a bare $ sign."},
    "lines": {"type": "array", "items": obj(description=TEXT, quantity=NUMBER_OR_NULL, unit_price=NUMBER_OR_NULL, amount=NUMBER_OR_NULL)},
    "tax": NUMBER_OR_NULL,
    "total": NUMBER_OR_NULL | {"description": "The final amount to pay, tax included, as printed. null if unreadable."},
}
TOOL = make_tool("record_document", "Record one purchase document. Use null for anything it doesn't state.", **FIELDS)


def request_params(content: str, tool: dict = TOOL, max_tokens: int = 16000) -> dict:
    """The body of one extraction request. The Batch API (S6.5) takes exactly the same body."""
    return {"model": MODEL, "max_tokens": max_tokens, "system": SYSTEM, "tools": [tool],
            # auto, because current models refuse a forced choice. At most one call: one document, one record.
            "tool_choice": {"type": "auto", "disable_parallel_tool_use": True},
            "messages": [{"role": "user", "content": content}]}


def as_document(text: str) -> str:
    return f"<document>\n{text}\n</document>\nRecord this document by calling the tool."


def read_record(response) -> tuple[dict | None, str]:
    """(record, "") or (None, what went wrong). Only a reply that stopped for tool_use holds a usable record."""
    if response.stop_reason == "end_turn":
        return None, "no tool call"
    if response.stop_reason != "tool_use":
        return None, response.stop_reason  # max_tokens, refusal, schema_enforcement_failed
    return next(b.input for b in response.content if b.type == "tool_use"), ""


def extract(client, content: str, tool: dict = TOOL) -> dict:
    """One record from one document. Asks a second time if there was no tool call or the schema was not met."""
    problem = ""
    for _ in range(2):
        record, problem = read_record(client.messages.create(**request_params(content, tool)))
        if record is not None:
            return record
        if problem in ("refusal", "max_tokens"):
            break  # asking again unchanged would most likely stop the same way
    raise RuntimeError(f"no usable record: {problem}")


def total_gap(record: dict) -> float | None:
    """Printed total minus (lines + tax). Anything but 0 means a misread, or a mistake in the document.
    None when an amount is missing, so there is nothing to add up."""
    amounts = [line["amount"] for line in record["lines"]] + [record["total"]]
    if None in amounts:
        return None
    return round(record["total"] - sum(amounts[:-1]) - (record["tax"] or 0), 2)
