"""
Topic 1.11 · Error classification — tool, reasoning, and environment errors
Domain 1 · Agentic Architecture & Orchestration (27%)

WHAT THE EXAM TESTS
  - Three classes, three different responses:
      tool error         - the tool ran and failed (bad input, not found, validation). Feed the
                           error back as tool_result is_error=True so the model can correct itself.
      reasoning error    - the model's output is wrong (wrong tool, hallucinated fact, plan
                           contradicts data). Detect with validation/checks; re-prompt or escalate.
      environment error  - infrastructure failed (rate limit 429, 5xx/529 overloaded, timeout,
                           network). Retry with backoff in CODE; the model need not see it.
  - Persistent client errors (400, 401, 403, 404) are not retryable: the same request fails again.

KEY IDEAS
  - Classify FIRST, then pick the recovery. One generic "retry 3 times" rule is the classic
    wrong answer: it wastes calls on 400s and hammers an overloaded server.
  - Reasoning errors are silent: nothing raises. Only checks (schemas, assertions, a verifier)
    catch them.
  - Distractor: "hide tool errors from the model and return an empty result". The model then
    reasons from missing data as if it were a real answer.

RUN
  python 05-reliability/error_classification.py     # offline
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Kind(str, Enum):
    TOOL = "tool"
    REASONING = "reasoning"
    ENVIRONMENT = "environment"


@dataclass
class Classified:
    kind: Kind
    retryable: bool
    action: str


TRANSIENT_STATUS = {408, 409, 429, 500, 502, 503, 504, 529}


def classify(event: dict) -> Classified:
    """
    One place that maps raw failures to a class and a recovery action.
    The input is whatever your harness observed: an HTTP status, a tool
    exception, or a failed output check.
    """
    # ---- environment: the platform or network failed, not the logic -------
    if "http_status" in event:
        status = event["http_status"]
        if status in TRANSIENT_STATUS:
            return Classified(Kind.ENVIRONMENT, True, "retry in code with exponential backoff + jitter")
        return Classified(Kind.ENVIRONMENT, False, "abort: fix the request (auth, model id, payload)")
    if event.get("network") in {"timeout", "connection_reset"}:
        return Classified(Kind.ENVIRONMENT, True, "retry in code with backoff")

    # ---- tool: the tool ran and reported a problem the model can fix -------
    if "tool_error" in event:
        return Classified(Kind.TOOL, False, "return tool_result is_error=True with a clear message; let the model retry with corrected input")

    # ---- reasoning: output exists but fails a check ------------------------
    if event.get("check_failed"):
        return Classified(Kind.REASONING, False, "re-prompt with the failed check as feedback (bounded), then escalate")

    return Classified(Kind.REASONING, False, "unknown: log, stop, escalate")


def tool_error_result(tool_use_id: str, message: str) -> dict:
    """
    How a tool error goes back to Claude: same tool_use_id, is_error=True,
    and a message that says what to change (not a raw stack trace).
    """
    return {"type": "tool_result", "tool_use_id": tool_use_id, "is_error": True, "content": message}


if __name__ == "__main__":
    events = [
        {"http_status": 429},
        {"http_status": 529},
        {"http_status": 400},
        {"network": "timeout"},
        {"tool_error": "customer_id 'C9' not found; ids look like C-12345"},
        {"check_failed": "refund amount exceeds order total"},
    ]
    for e in events:
        c = classify(e)
        print(f"{str(e):<62} {c.kind.value:<12} retryable={c.retryable!s:<5} -> {c.action}")
    print(tool_error_result("toolu_01", "customer_id 'C9' not found; ids look like C-12345"))
