"""For calibration/report.py and the tests: a stand-in for Claude, so the project runs without a key.

It plays back answers that were written by hand. Which one it gives depends on the prompt that the code really sent: with
examples in it, the answer from replies_with_examples.jsonl, and without them the old answer from claims/labelled.jsonl. So
the better numbers are an assumption, not a measurement. Run with --live to see what Claude does."""

import json
import re
from pathlib import Path

from claude_env import reply, text

HERE = Path(__file__).resolve().parent


def _records(path: Path) -> dict[str, dict]:
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    return {row["claim_id"]: row["record"] for row in rows}


OLD = _records(HERE.parent / "claims" / "labelled.jsonl")
WITH_EXAMPLES = _records(HERE / "replies_with_examples.jsonl")


def scripted_claude(**request):
    """One reply. It gets the same arguments as client.messages.create()."""
    claim_id = re.search(r"VEH-\d{4}", request["messages"][0]["content"])[0]
    known = WITH_EXAMPLES if "<example>" in request["system"] else OLD
    return reply("end_turn", text(json.dumps(known[claim_id])))
