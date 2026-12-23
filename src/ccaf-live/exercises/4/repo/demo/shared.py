"""
Parts that several scripts use: short ways to write a reply, and the findings every
synthesis works with.
"""

from __future__ import annotations

import json

from claude_env import reply, text, tool_use


def agent_call(block_id: str, name: str, task: str, brief: str):
    """The coordinator asks for a subagent."""
    return tool_use(block_id, "Agent", {"subagent_type": name, "description": task, "prompt": brief})


def as_json(**data):
    """A final reply that follows a schema."""
    return reply("end_turn", text(json.dumps(data)))


def finding(claim: str, evidence: str, source: str, published: str | None) -> dict:
    return {"content": {"claim": claim, "evidence": evidence}, "metadata": {"source": source, "published": published}}


READ_BOTH = reply("tool_use", tool_use("d1", "read_document", {"name": "council-staff-survey.pdf"}),
                  tool_use("d2", "read_document", {"name": "mentoring-review.pdf"}))
DOCUMENTS_REPORT = reply("end_turn", text(
    "- Staff at home two or more days a week resigned 25% less often. council-staff-survey.pdf, 2025-01-20\n"
    "- New starters in fully remote teams received 20% less written feedback. mentoring-review.pdf, 2024-09-05"))

TRIAL = finding("Two days a week at home cut resignations by 28%.",
                "those working two days a week at home resigned 28% less often",
                "https://example.org/studies/hybrid-trial", "2025-03-10")
SURVEY = finding("Staff at home two or more days a week resigned less often.",
                 "Staff who worked at home at least two days a week resigned 25% less often than office staff",
                 "council-staff-survey.pdf", "2025-01-20")
MENTORING = finding("New starters in fully remote teams get less written feedback.",
                    "New starters in fully remote teams received 20% less written feedback in their first six months",
                    "mentoring-review.pdf", "2024-09-05")
# Keeps what each source measured: the trial two days a week, the survey two days or more.
RESIGN_TEXT = ("Staff who work at home two or more days a week resign less often: 28% less in a trial of two days a week at "
               "home, 25% less in a staff survey that counted two days or more.")
