"""
S6.1 · Tool use with a JSON schema: the record is the tool's input
Domain 4 · Prompt Engineering & Structured Output (20%)

WHAT THE EXAM TESTS
  - Tool use with a JSON schema is the reliable way to get structured
    output: the tool's input IS the record.
  - tool_choice: "auto" lets Claude answer in text instead, "any" makes
    it call one of the tools, {"type": "tool", "name": ...} makes it
    call that one, for example extract_metadata before the enrichment
    steps.
  - Several extraction tools and an unknown document type: the exam
    answer is "any". A tool for "none of these" keeps a new type out of
    the wrong one.
  - A strict schema removes syntax errors. It does not make the values
    right (S6.4).

KEY IDEAS
  - What to use now: most current models, including the default here,
    answer "any" and "tool" with a 400 error. So: "auto", strict: true,
    an instruction to call a tool, and a check that a call was made.
  - Distractor: "leave tool_choice on auto; a record always comes back".
    Wrong: auto allows a plain text reply.
  - Distractor: "force record_invoice, so that a tool is always called".
    Wrong here: nobody knows the type yet, so every receipt would be
    recorded as an invoice.
  - Distractor: "ask for JSON in the prompt and parse the reply". Wrong:
    one sentence around the JSON, or one missing comma, and the import
    job stops.

RUN
  python -m extraction.extract          scripted replies, no key needed
  python -m extraction.extract --live   real Claude, with your key
"""

from __future__ import annotations

from claude_env import MODEL
from schemas.tools import BY_TYPE, RECORD_TOOL, to_record

SYSTEM = ("You extract purchase documents for an accounts payable team. Copy what the document says; never guess, "
          "and never correct its arithmetic. Dates are YYYY-MM-DD. Record the document by calling a tool once.")
MAX_TRIES = 2

# Step 2: We don't know the type in advance, so the exam answer is {"type": "any"}. Most current models
# refuse that, so we send "auto" and put the demand in the prompt. "At most one call" still works with auto.
TOOL_CHOICE = {"type": "auto", "disable_parallel_tool_use": True}
INSTRUCTION = "Record this document by calling the tool that fits it."
FIRMER = "Your whole reply must be one tool call. No text."


class NoRecord(RuntimeError):
    """Claude gave no usable record. The message says why; a person takes the document."""


def quiet(line: str) -> None:
    """The default log: say nothing."""


def as_document(text: str) -> str:
    return f"<document>\n{text}\n</document>\n{INSTRUCTION}"


def request_params(content: str, tools: list[dict] | None = None, max_tokens: int = 16000) -> dict:
    """The body of one extraction request. The Batch API (S6.5) takes exactly the same body."""
    return {"model": MODEL, "max_tokens": max_tokens, "system": SYSTEM, "tools": tools or [RECORD_TOOL],
            "tool_choice": TOOL_CHOICE, "messages": [{"role": "user", "content": content}]}


def read_call(response) -> tuple:
    """(the tool call, "") or (None, what went wrong). Only a reply that stopped for tool_use holds a usable record."""
    if response.stop_reason == "end_turn":
        return None, "no tool call"
    if response.stop_reason != "tool_use":
        # max_tokens, refusal, model_context_window_exceeded, schema_enforcement_failed
        return None, response.stop_reason
    return next(block for block in response.content if block.type == "tool_use"), ""


def extract(client, content: str, tools: list[dict] | None = None, log=quiet) -> dict:
    """The record of one document. Raises NoRecord when Claude gives none."""
    why = ""
    for attempt in range(1, MAX_TRIES + 1):
        response = client.messages.create(**request_params(content, tools))

        # Step 3: Check that a call was made before reading one. With "auto" the reply can be plain text, and a
        # reply cut off (max_tokens, model_context_window_exceeded), refused, or marked schema_enforcement_failed
        # holds nothing to save. A reply cut off by max_tokens goes to a person here: twice the room would need
        # streaming, and the night batch (S6.5) gives it. More room can't help model_context_window_exceeded.
        call, why = read_call(response)
        if why:
            log(f"[3]   try {attempt}: {why}, so no record")
            if why in ("refusal", "max_tokens", "model_context_window_exceeded"):
                break  # the same request would most likely stop the same way
            content = f"{content}\n{FIRMER}"
            continue

        # Step 4: The input is already a dict that fits the schema: no JSON to cut out of a sentence. With one
        # tool per type, the tool's name also tells us which kind of document it was.
        log(f"[4]   try {attempt}: {call.name}")
        return to_record(call)

    raise NoRecord(why)


def main() -> None:
    from claude_env import get_client
    from demo.extract_replies import DOCS, SCRIPT
    from documents.reader import read_document
    from explain import explained

    say = explained({
        1: "Claude records each document by calling a tool. The call's input is the record, and strict holds it to the schema.",
        2: '"any" would force a tool call, but most current models reject it. With "auto", the prompt has to ask for one.',
        3: "Not every reply holds a record: auto allows plain text, and a reply can be refused or cut short. So check first.",
        4: "A tool was called, so there is a record: a dict that fits the schema. The tool's name gives the document type.",
    })
    say("[1] tools: " + ", ".join(f"{t['name']} (strict)" for t in BY_TYPE))
    say(f"[2] tool_choice: {TOOL_CHOICE['type']}   (exam answer: any)")
    client = get_client(SCRIPT)
    for doc_id in DOCS:
        print(f"\n    document {doc_id}")
        try:
            record = extract(client, as_document(read_document(doc_id)), BY_TYPE, log=say)
            for name, value in (record | {"lines": len(record["lines"])}).items():
                print(f"      {name:<16} {'null' if value is None else value}")
        except NoRecord as why:
            print(f"      to a person: {why}")


if __name__ == "__main__":
    main()
