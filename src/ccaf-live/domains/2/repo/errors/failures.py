"""
The one form of every error: category, can it repeat, what to do now.

MCP itself knows one thing about a failed tool: isError on the result.
  - Which kind of failure it was, and what may help,
    the tool says inside the result.
  - The field names are an agreement between our tools and our agent.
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
    #   Good practice: Return tool errors in one fixed form: a category, a yes or no on retrying, a message for the customer and one for the agent, so the model and your code can act on them.

    #   Bad practice: Sending a raw exception or a bare code as the error: the model can't tell whether a retry may help, and may pass internal details on to the customer.

    # Step 2:

    # Every Failure has a category, one of the five kinds in Category (transient, validation, business, permission, unknown).
    category: Category

    # user_message is the description for the customer, in plain words: no codes, no names of systems.
    user_message: str

    # system_message is the description for the agent and the ticket: what exactly happened.
    system_message: str

    # is_retryable is False unless the code that raises the Failure knows the very same call may work a moment later.
    is_retryable: bool = False

    # partial_results holds what is known or still possible in spite of the error; None when there is nothing.
    partial_results: dict | None = None

    # suggested_alternatives lists what can be done instead; None when there is nothing.
    suggested_alternatives: list[str] | None = None

    # We define as_result(): it turns a Failure into the MCP tool result the model reads (-> dict); call_tool() in errors/payout_tools.py and escalate() in errors/recovery.py call it.
    def as_result(self, attempted_action: str) -> dict:
        # We gather the fields in a dict under the names our agent expects (errorCategory, isRetryable, ...), with the action that was tried.
        error = {"errorCategory": self.category.value, "isRetryable": self.is_retryable, "user_message": self.user_message,
                 "system_message": self.system_message, "attempted_action": attempted_action,
                 "partial_results": self.partial_results, "suggested_alternatives": self.suggested_alternatives}

        # We keep only the fields that have a value, leaving out the ones that are None (the braces are a short for loop).
        filled = {name: value for name, value in error.items() if value is not None}

        # We return the MCP shape: the fields as JSON text (json.dumps) in content, and isError True on the result itself.
        return {"content": [{"type": "text", "text": json.dumps(filled)}], "isError": True}
