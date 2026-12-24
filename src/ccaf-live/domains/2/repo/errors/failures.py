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
    # Step 2: Return structured error metadata: errorCategory, an isRetryable boolean, human-readable descriptions.
    #
    #   An error is a message to whoever acts next, and it has several readers. Code and Claude need a category and a yes or no: may this very call be repeated? The customer needs a sentence without codes, such as "We can pay $500.00 a week", and the agent and the person who takes over need what exactly happened: "Weekly limit $500.00, this week so far $0.00, asked for $565.00."
    #
    #   Good practice: Return tool errors in one fixed form: a category, a yes or no on retrying, a message for the customer and one for the agent, so Claude and your code can act on them.
    #   Bad practice: Sending a raw exception or a bare code as the error: Claude can't tell whether a retry may help, and may pass internal details on to the customer.
    #
    #   So every Failure has the same fields, and as_result(attempted_action) sends it in the MCP isError flag pattern for communicating tool failures back to the agent: isError true on the result says "this call failed", and the fields go inside it as JSON text.
    # category is one of the five values of Category; as_result() sends it as errorCategory.
    category: Category
    # user_message and system_message are the two human-readable descriptions: one for the customer, one for the agent.
    user_message: str  # for the customer: no codes, no names of systems
    system_message: str  # for the agent and the ticket: what exactly happened
    # is_retryable is False unless the code that raises the Failure knows that the same call may work a moment later.
    is_retryable: bool = False  # could the very same call work a moment later?
    partial_results: dict | None = None  # what is known or still possible in spite of the error
    suggested_alternatives: list[str] | None = None  # what can be done instead

    # Turns a Failure into the tool result Claude reads: isError true, the fields as JSON text.
    # Called as failure.as_result(action) in call_tool(), errors/payout_tools.py,
    # and in errors/recovery.py.
    # In the Agent SDK, a @tool handler returns the same shape:
    # {"content": [...], "is_error": True}.
    def as_result(self, attempted_action: str) -> dict:
        """The error as an MCP tool result. isError stays on the result; everything else is JSON inside it."""
        error = {"errorCategory": self.category.value, "isRetryable": self.is_retryable, "user_message": self.user_message,
                 "system_message": self.system_message, "attempted_action": attempted_action,
                 "partial_results": self.partial_results, "suggested_alternatives": self.suggested_alternatives}
        filled = {name: value for name, value in error.items() if value is not None}
        return {"content": [{"type": "text", "text": json.dumps(filled)}], "isError": True}
