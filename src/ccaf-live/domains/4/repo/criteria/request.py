"""
What is sent for one pull request, and how the reply is read.

  for_claude()     takes the notes for people out of criteria/rules.md
  review_request() builds the body of one request: the rules as the
                   system prompt, the change as the message,
                   and a JSON schema for the findings
  read_findings()  gives a list only when Claude finished

A review that broke off raises NotReviewed:
it must never look like "nothing found".
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from backend.changes import numbered
from claude_env import MODEL

RULES = Path(__file__).resolve().with_name("rules.md")
REPORT, LEAVE_OUT, LEVEL = "Report", "Leave out", "Level"  # the ## parts of the rules
LEVELS = ["high", "medium", "low"]

# Names for the types below, from the inside out.
# One part's ### names -> their text: {"logic": "logic\nThe code ..."}
Names = dict[str, str]

# Each ## part of the rules -> its names: {"Report": {"logic": ...}}
Parts = dict[str, Names]


class NotReviewed(RuntimeError):
    """There is no usable review of this pull request. The message says why; a person takes it."""


def without_notes(path: Path) -> str:
    """A prompt file as Claude gets it: the <!-- notes for people --> are taken out."""
    return re.sub(r"<!--.*?-->\n?", "", path.read_text(encoding="utf-8"), flags=re.S).strip()


def for_claude(path: Path = RULES) -> str:
    """The rules without the notes. Rules with a gap stop the run: Claude would have to guess there."""
    text = without_notes(path)
    if missing := gaps(text):
        raise SystemExit(f"{path.name} is not complete: {'; '.join(missing)}")
    return text


def parts(text: str) -> Parts:
    """{part: {name: its text}} for the ## parts and the ### names in them."""
    found = {}
    for part in re.split(r"^## ", text, flags=re.M)[1:]:
        title, *names = re.split(r"^### ", part, flags=re.M)
        found[title.splitlines()[0].strip()] = {n.splitlines()[0].strip(): n for n in names}
    return found


def gaps(text: str) -> list[str]:
    """A part that is missing, a level without a definition, a name without an example."""
    have = parts(text)
    found = [f"no part {name!r}" for name in (REPORT, LEAVE_OUT, LEVEL) if not have.get(name)]
    found += [f"level {name} is not defined" for name in LEVELS if name not in have.get(LEVEL, {})]
    return found + [f"{name} has no example" for names in have.values() for name, body in names.items() if "```" not in body]


def findings_schema(categories: list[str], confidence: bool = False) -> dict:
    """The shape of a review. It fixes the fields and the names, not what counts as a problem: that is in the rules.
    A short field comes last in each finding, because a list can stop after its first item when long text is last."""
    fields = {
        "file": {"type": "string", "description": "As in the change, for example paydesk/bank.py"},
        "line": {"type": "integer", "description": "The number in front of the line"},
        "category": {"type": "string", "enum": categories},
        "problem": {"type": "string", "description": "What is wrong, in one sentence"},
        "goes_wrong": {"type": "string", "description": "The input or event, and what happens then"},
        "level": {"type": "string", "enum": LEVELS},
    }
    if confidence:
        fields["confidence"] = {"type": "number", "description": "0 to 1: how sure you are"}
    finding = {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}
    return {"type": "object", "properties": {"findings": {"type": "array", "items": finding}},
            "required": ["findings"], "additionalProperties": False}


def review_request(pr: str, system: str, schema: dict) -> dict:
    """The body of one request. Every pull request gets the same system prompt; only the message differs."""
    return {"model": MODEL, "max_tokens": 16000, "system": system,
            "messages": [{"role": "user", "content": f"Review this change.\n\n<change>\n{numbered(pr)}\n</change>"}],
            "output_config": {"format": {"type": "json_schema", "schema": schema}}}


def read_findings(response) -> list[dict]:
    """The findings of a finished review. [] means that Claude read the change and has nothing to say."""
    if response.stop_reason != "end_turn":  # max_tokens, refusal, schema_enforcement_failed: the JSON can be cut off
        raise NotReviewed(response.stop_reason)
    texts = [b.text for b in response.content if b.type == "text"]
    try:
        found = json.loads(texts[-1])["findings"]
    except (IndexError, ValueError, KeyError, TypeError):
        found = None
    if not isinstance(found, list):
        raise NotReviewed("the reply holds no list of findings")
    return found
