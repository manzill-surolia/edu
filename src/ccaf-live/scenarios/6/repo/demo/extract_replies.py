"""For extraction/extract.py. The second document gets a text answer first, which tool_choice "auto" allows."""

from claude_env import reply, text, tool_use
from evals.labels import label
from schemas.tools import BY_TYPE


def typed_call(tool_name: str, doc_id: str):
    """Claude calls a tool made for one document type, with the right answer for each field that tool has."""
    fields = next(tool["input_schema"]["properties"] for tool in BY_TYPE if tool["name"] == tool_name)
    return tool_use("t1", tool_name, {name: label(doc_id)[name] for name in fields})


DOCS = ("KB-2041", "HH-005518")
SCRIPT = [
    reply("tool_use", typed_call("record_invoice", "KB-2041")),
    reply("end_turn", text("This looks like a till receipt from Harbour Hardware for $11.75.")),
    reply("tool_use", typed_call("record_receipt", "HH-005518")),
]
