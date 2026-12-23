"""
S1.2 · Tool results Claude can act on: ok(), and fail() with a category, isRetryable and a next move

  errorCategory   example                              what the agent should do
  transient       the order system timed out           send the same call once more
  validation      order_id "1001"                      correct the call, or ask the customer
  validation      order A-9999 doesn't exist           ask the customer for the number
  business        the refund is above the order total  explain the rule to the customer
                  or more than 30 days after delivery
  permission      the order is someone else's          stop, and don't share its details
"""

from __future__ import annotations

import json


def ok(data: dict) -> dict:
    return {"content": [{"type": "text", "text": json.dumps(data)}], "isError": False}


def fail(category: str, retryable: bool, message: str) -> dict:
    """isRetryable answers one question: could this same call work if it is simply sent again?"""
    error = {"errorCategory": category, "isRetryable": retryable, "message": message}
    return {"content": [{"type": "text", "text": json.dumps(error)}], "isError": True}


def read_result(response) -> dict:
    """The JSON object inside a tool result. {} when it holds plain text or nothing."""
    if isinstance(response, dict) and "content" in response:
        response = response["content"]
    if isinstance(response, list):
        response = response[0].get("text", "") if response else ""
    try:
        data = json.loads(response) if isinstance(response, str) else response
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}
