"""
D2.2 · The one form of every error: a category, may the same call be repeated, and what to do now

MCP itself knows one thing about a failed tool: isError on the result. Which kind of failure it was and what may help is
for the tool to say, inside the result. The names of these fields are an agreement between our tools and our agent.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from enum import Enum


class Category(str, Enum):
    TRANSIENT = "transient"  # a system is slow or down: nothing is wrong with the call
    VALIDATION = "validation"  # the input is wrong: change it first
    BUSINESS = "business"  # a rule says no: explain it, and offer what is still possible
    PERMISSION = "permission"  # this account may not do it: a specialist decides
    UNKNOWN = "unknown"  # a fault in our own code


@dataclass(eq=False)
class Failure(Exception):
    # Step 2: Give every error the same fields. The category and isRetryable are for a decision, so code can read
    # them too. One text is for the customer, the other is for the agent and the person who takes over.
    category: Category
    user_message: str  # for the customer: no codes, no names of systems
    system_message: str  # for the agent and the ticket: what exactly happened
    is_retryable: bool = False  # could the very same call work a moment later?
    partial_results: dict | None = None  # what is known or still possible in spite of the error
    suggested_alternatives: list[str] | None = None  # what can be done instead

    def as_result(self, attempted_action: str) -> dict:
        """The error as an MCP tool result. isError stays on the result; everything else is JSON inside it."""
        error = {"errorCategory": self.category.value, "isRetryable": self.is_retryable, "user_message": self.user_message,
                 "system_message": self.system_message, "attempted_action": attempted_action,
                 "partial_results": self.partial_results, "suggested_alternatives": self.suggested_alternatives}
        filled = {name: value for name, value in error.items() if value is not None}
        return {"content": [{"type": "text", "text": json.dumps(filled)}], "isError": True}
