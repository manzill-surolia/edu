"""
C4.3 · How much of the login flow has a run read, and how much of it reached the engineer?

login_flow.json lists the six steps of the flow, found by reading the code. The check compares them with what the run
really did: the text that went back to Claude, and the answer that came out. It never asks Claude if it is done.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

LABEL = json.loads((Path(__file__).parent / "login_flow.json").read_text(encoding="utf-8"))
QUESTION, FLOW = LABEL["question"], LABEL["steps"]


def sent_back(messages: list[dict]) -> str:
    """The text of every tool result in the conversation."""
    return "\n".join(part["content"] for message in messages if message["role"] == "user" and isinstance(message["content"], list)
                     for part in message["content"])


def steps_read(run) -> list[str]:
    """The steps whose function Claude has seen: its def line was in a result."""
    seen = sent_back(run.messages)
    return [step["file"] for step in FLOW if re.search(rf"\bdef {step['function']}\(", seen)]


def steps_told(run) -> list[str]:
    """The steps in the answer. A file that is named but was never read is a guess and doesn't count."""
    return [file for file in steps_read(run) if file.split("/")[-1] in run.answer]
