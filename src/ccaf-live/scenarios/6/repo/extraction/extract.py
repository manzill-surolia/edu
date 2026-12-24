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

# Step 2: Set tool_choice: "auto", where the model may return text instead of calling a tool, and ask for the call.
#
#   tool_choice is the request setting that says whether Claude must call a tool. "any" would force a call, just what an extraction wants, but most current models reject it. With "auto", Claude may answer a scanned till slip with a friendly sentence instead, and a sentence is no record.
#
#   Good practice: ask for the tool call in the prompt when tool_choice is "auto", because auto lets Claude answer in plain text instead of calling a tool.
#   Bad practice: leaving the prompt silent with "auto" and assuming a tool call comes back: some replies are plain text, and code that expects a call has nothing to read.
#
#   So we send "auto", allow one call per reply, and ask for the call in the prompt itself: request_params(content, tools, max_tokens) puts TOOL_CHOICE into every request, and as_document(text) adds INSTRUCTION.
# "auto" lets Claude choose, and disable_parallel_tool_use keeps it to at most one tool call per reply, so one reply is one record.
TOOL_CHOICE = {"type": "auto", "disable_parallel_tool_use": True}
# The prompt asks for the call, because "auto" alone doesn't make Claude call a tool.
INSTRUCTION = "Record this document by calling the tool that fits it."
# A firmer line for the next try, when a reply gave no record: extract(client, content, tools, log) adds it to the content.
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

        # Step 3: Check that the model calls a tool rather than returning conversational text, before reading the call.
        #
        #   With "auto", a reply can be plain text with no tool call at all, and some replies hold nothing to save: one cut off by max_tokens (the length limit we set), a refusal, or schema_enforcement_failed (the call broke the schema). In this scripted run the Harbour Hardware till slip first comes back as text.
        #
        #   Good practice: check stop_reason before you read a reply: only "tool_use" means a finished tool call is there, and retry only when the same request could go better.
        #   Bad practice: reading the first tool_use block without checking why the reply stopped: a text answer or a refusal has none, and a reply cut off at max_tokens may hold half of one.
        #
        #   So we look at why the reply stopped before we read anything, and try once more only when that can help: read_call(response) checks, inside extract(client, content, tools, log), for up to MAX_TRIES (2) tries.
        # read_call(response) gives the tool call, or what went wrong: "no tool call", or the stop_reason, such as max_tokens or refusal.
        call, why = read_call(response)
        if why:
            log(f"[3]   try {attempt}: {why}, so no record")
            # The same request would most likely stop the same way: a refusal, max_tokens (twice the room would need streaming; batch/failures.py gives it), or a document too long for the model.
            if why in ("refusal", "max_tokens", "model_context_window_exceeded"):
                break
            # Plain text, or a reply that broke the schema, may go right next time: send it again with FIRMER at the end.
            content = f"{content}\n{FIRMER}"
            continue

        # Step 4: Extract structured data from the tool_use response: the input of the tool call is the record.
        #
        #   This is where the system extracts information from the document. The input Claude gave the tool is already a dict that fits the schema, so there is no JSON to cut out of a text and nothing to parse: for KB-2041 it holds the vendor Kestrel Bearings Ltd, two lines and the total 174.6.
        #
        #   Good practice: take structured output from the tool call's input, which arrives already parsed, instead of asking for JSON in the text and parsing it yourself.
        #   Bad practice: asking Claude to write JSON inside its answer and cutting it out of the text: a word before it or a missing bracket breaks the parse.
        #
        #   So we take that input as it is and only give it the one shape every folder works with: to_record(call) does it, and extract(client, content, tools, log) returns it.
        # The log names the tool that was called, so it shows which type Claude decided the document is.
        log(f"[4]   try {attempt}: {call.name}")
        # to_record(call) adds the doc_type the tool's name gives (record_invoice: invoice), and null for the fields that tool doesn't have.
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
