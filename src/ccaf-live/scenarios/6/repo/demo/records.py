"""Turns records into scripted replies. Most of them start from the right answer in evals/labels.json."""

from claude_env import reply, tool_use


def record_replies(*records: dict) -> list:
    """One reply per record: Claude calls record_document with it."""
    return [reply("tool_use", tool_use(f"t{n}", "record_document", record)) for n, record in enumerate(records, 1)]
