"""
S6.1 · Tool use with a JSON schema: make the record the tool's input
Scenario 6 · Structured Data Extraction

WHAT THE EXAM TESTS
  - Tool use with a JSON schema is the reliable way to get structured output: the tool's input IS the record.
  - tool_choice: "auto" lets Claude answer in text instead, "any" makes it call one of the tools,
    {"type": "tool", "name": ...} makes it call that one.
  - Several extraction tools and an unknown document type: the exam answer is "any".
  - A strict schema removes syntax errors. It does not make the values right (page S6.4).

EXAM TRAP
  Leaving "auto" and assuming a record always comes back. "auto" allows a plain text reply.

WHAT TO USE NOW
  Current models, including the default here, answer "any" and "tool" with a 400 error. So: "auto", strict: true,
  an instruction to call a tool, and a check that a call was made.

RUN
  python 01_tool_with_schema.py          scripted replies, no key needed
  python 01_tool_with_schema.py --live   real Claude, with the key in your .env file
"""

from __future__ import annotations

import json

from claude_env import MODEL, get_client, reply, text, tool_use
from documents import DOCUMENTS

SYSTEM = "You extract purchase documents for an accounts payable team. Copy what the document says; never guess."
MAX_TRIES = 2


def schema(**fields: dict) -> dict:
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


# Step 1: One tool per document type. Nothing "runs" when Claude calls it: the schema describes the record
# we want, and the call's input is that record. strict: true makes the API hold the input to the schema.
# (Every field here must have a value. S6.2 shows why that is a problem, and the fix.)
TOOLS = [
    {"name": "record_invoice", "strict": True,
     "description": "Record a supplier invoice: a request for payment, with a number and a due date.",
     "input_schema": schema(vendor={"type": "string"}, invoice_number={"type": "string"},
                            due_date={"type": "string", "description": "YYYY-MM-DD"}, total={"type": "number"})},
    {"name": "record_receipt", "strict": True,
     "description": "Record a till or card receipt: proof that a purchase was already paid.",
     "input_schema": schema(vendor={"type": "string"}, paid_on={"type": "string", "description": "YYYY-MM-DD"},
                            total={"type": "number"})},
]

# Step 2: We don't know the type in advance, so the exam answer is {"type": "any"}. Current models refuse
# that, so we send "auto" and put the demand in the prompt. "At most one call" still works with auto.
TOOL_CHOICE = {"type": "auto", "disable_parallel_tool_use": True}
INSTRUCTION = "Record this document by calling the tool that fits it."
FIRMER = "Your whole reply must be one tool call: record_invoice or record_receipt. No text."


def extract(client, document: str) -> tuple[str, dict] | None:
    """(tool name, record), or None if Claude never made a usable call."""
    instruction = INSTRUCTION
    for attempt in range(1, MAX_TRIES + 1):
        response = client.messages.create(
            model=MODEL, max_tokens=16000, system=SYSTEM, tools=TOOLS, tool_choice=TOOL_CHOICE,
            messages=[{"role": "user", "content": f"<document>\n{document}\n</document>\n{instruction}"}])

        # Step 3: Check that a call was made before reading one. With "auto" the reply can be plain text, and a
        # reply cut off by max_tokens, refused, or marked schema_enforcement_failed holds nothing to save.
        if response.stop_reason != "tool_use":
            print(f"[3]   try {attempt}: {response.stop_reason}, no record")
            if response.stop_reason in ("refusal", "max_tokens"):
                break  # the same request would most likely stop the same way: a person takes this one
            instruction = FIRMER
            continue

        # Step 4: The input is already a dict that fits the schema: no JSON to cut out of a sentence. The
        # tool's name tells us which kind of document it was.
        call = next(block for block in response.content if block.type == "tool_use")
        print(f"[4]   try {attempt}: {call.name}")
        return call.name, call.input
    return None


# Scripted Claude. The second document gets a text answer first, which "auto" allows.
SCRIPT = [
    reply("tool_use", tool_use("t1", "record_invoice", {
        "vendor": "Kestrel Bearings Ltd", "invoice_number": "KB-2041", "due_date": "2026-12-12", "total": 174.6})),
    reply("end_turn", text("This looks like a till receipt from Harbour Hardware for $11.75.")),
    reply("tool_use", tool_use("t2", "record_receipt", {
        "vendor": "Harbour Hardware", "paid_on": "2026-11-14", "total": 11.75})),
]

if __name__ == "__main__":
    print("[1] tools: " + ", ".join(f"{t['name']} (strict)" for t in TOOLS))
    print(f"[2] tool_choice: {TOOL_CHOICE['type']}   (exam answer: any)")
    claude = get_client(SCRIPT)
    for doc_id in ("KB-2041", "HH-005518"):
        print(f"\n    document {doc_id}")
        found = extract(claude, DOCUMENTS[doc_id])
        print("      " + (json.dumps(found[1], indent=1).replace("\n", "\n      ") if found else "sent to a person"))
