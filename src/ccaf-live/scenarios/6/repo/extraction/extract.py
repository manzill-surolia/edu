"""
Extract a record from a purchase document with a strict tool.

Claude records the document by calling a tool; the call's input is it.
  - The tools are in schemas/tools.py.
  - The other programs reuse request_params() and extract().

Run:
  python -m extraction.extract          scripted replies, no key needed
  python -m extraction.extract --live   real Claude, with your key
"""

from __future__ import annotations

from claude_env import MODEL
from schemas.tools import BY_TYPE, RECORD_TOOL, to_record

SYSTEM = ("You extract purchase documents for an accounts payable team. Copy what the document says; never guess, "
          "and never correct its arithmetic. Dates are YYYY-MM-DD. Record the document by calling a tool once.")
MAX_TRIES = 2

# Step 2: Send tool_choice "auto", and ask for the tool call in the prompt.
#   Why: the type isn't known in advance, and most current models
#   refuse {"type": "any"}, which would force a call.
#   - "At most one call" still works with auto.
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
    """The body of one extraction request. The Batch API (batch/nightly.py) takes exactly the same body."""
    return {"model": MODEL, "max_tokens": max_tokens, "system": SYSTEM, "tools": tools or [RECORD_TOOL],
            "tool_choice": TOOL_CHOICE, "messages": [{"role": "user", "content": content}]}


def read_call(response) -> tuple:
    """(the tool call, "") or (None, what went wrong). Only a reply that stopped for tool_use holds a usable record."""
    if response.stop_reason == "end_turn":
        return None, "no tool call"
    if response.stop_reason != "tool_use":
        # max_tokens, refusal, model_context_window_exceeded,
        # schema_enforcement_failed
        return None, response.stop_reason
    return next(block for block in response.content if block.type == "tool_use"), ""


def extract(client, content: str, tools: list[dict] | None = None, log=quiet) -> dict:
    """The record of one document. Raises NoRecord when Claude gives none."""
    why = ""
    for attempt in range(1, MAX_TRIES + 1):
        response = client.messages.create(**request_params(content, tools))

        # Step 3: Check that a tool was called before reading the call.
        #   Why: with "auto" the reply can be plain text, and some replies
        #   hold nothing to save.
        #   - Cut off, refused, or schema_enforcement_failed: no record.
        #   - Cut off by max_tokens goes to a person here: twice the room
        #     would need streaming; batch/nightly.py gives it without.
        #   - More room can't help model_context_window_exceeded.
        call, why = read_call(response)
        if why:
            log(f"[3]   try {attempt}: {why}, so no record")
            if why in ("refusal", "max_tokens", "model_context_window_exceeded"):
                break  # the same request would most likely stop the same way
            content = f"{content}\n{FIRMER}"
            continue

        # Step 4: Take the call's input as the record.
        #   Why: it is already a dict that fits the schema; no JSON to cut out.
        #   - With one tool per type, the tool's name gives the document type.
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
    say(f"[2] tool_choice: {TOOL_CHOICE['type']}   (any: Claude must call a tool)")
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
