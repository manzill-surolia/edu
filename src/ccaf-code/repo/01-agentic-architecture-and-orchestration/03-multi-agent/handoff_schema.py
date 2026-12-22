"""
Topic 1.9 · Agent communication, handoff schemas, and error propagation
Domain 1 · Agentic Architecture & Orchestration (27%)

WHAT THE EXAM TESTS
  - Agents should hand off STRUCTURED messages (a schema), not free prose, so the receiver
    can validate them and code can route on fields.
  - A handoff carries: task id, status, result payload, confidence/evidence, and errors.
  - Error propagation: a failed subagent returns a structured error (type, retryable, detail)
    instead of raising through the whole system or silently returning partial text.
  - The receiver decides: retry, use a fallback, continue with partial results, or escalate.

KEY IDEAS
  - Validate at every boundary; reject malformed handoffs early (fail fast, close to the cause).
  - Keep the failure's context (which agent, which input) so the orchestrator can act on it.
  - Distractor: "the subagent should catch all errors and return an empty string". The caller
    then cannot tell 'nothing found' from 'tool crashed'.
  - Distractor: "pass raw exception tracebacks to the next agent". Pass a classified, concise error.

RUN
  python 03-multi-agent/handoff_schema.py     # offline
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class Status(str, Enum):
    SUCCESS = "success"
    PARTIAL = "partial"     # some items done; others failed
    FAILED = "failed"


@dataclass
class HandoffError:
    kind: str               # tool | reasoning | environment  (see 05-reliability/error_classification.py)
    retryable: bool
    detail: str


@dataclass
class Handoff:
    """
    The contract between agents. Every field is explicit, so the receiver never
    has to guess from prose whether the work succeeded.
    In a live system, subagents emit this through structured outputs
    (output_config.format = json_schema) and the orchestrator validates it.
    """
    task_id: str
    from_agent: str
    status: Status
    result: dict[str, Any] = field(default_factory=dict)
    evidence: list[str] = field(default_factory=list)
    errors: list[HandoffError] = field(default_factory=list)


def validate(h: Handoff) -> None:
    """
    Boundary checks: a SUCCESS must carry a result; a FAILED must say why.
    Catching a bad message here is cheaper than letting it confuse the next agent.
    """
    if h.status is Status.SUCCESS and not h.result:
        raise ValueError(f"{h.task_id}: success without a result")
    if h.status is not Status.SUCCESS and not h.errors:
        raise ValueError(f"{h.task_id}: {h.status.value} without errors")


def receive(h: Handoff) -> str:
    """
    The orchestrator's error-propagation policy, driven by fields, not text:
      success                 -> use result
      partial                 -> use what arrived, record the gap
      failed + retryable      -> retry the subtask (same brief)
      failed + not retryable  -> escalate with the preserved context
    """
    validate(h)
    if h.status is Status.SUCCESS:
        return f"use result {h.result}"
    if h.status is Status.PARTIAL:
        return f"continue with {h.result}; note gaps: {[e.detail for e in h.errors]}"
    if all(e.retryable for e in h.errors):
        return f"retry {h.task_id} from {h.from_agent}"
    return f"escalate {h.task_id}: {[asdict(e) for e in h.errors]}"


if __name__ == "__main__":
    samples = [
        Handoff("t1", "researcher", Status.SUCCESS, {"eu_sales_2025": "2.4M"}, ["source: acea.example"]),
        Handoff("t2", "extractor", Status.PARTIAL, {"pages_done": 8},
                errors=[HandoffError("tool", True, "pages 9-10 OCR timeout")]),
        Handoff("t3", "searcher", Status.FAILED, errors=[HandoffError("environment", True, "rate limited")]),
        Handoff("t4", "analyst", Status.FAILED, errors=[HandoffError("reasoning", False, "inputs contradict each other")]),
        Handoff("t5", "writer", Status.SUCCESS),  # malformed: success without result
    ]
    for h in samples:
        try:
            print(f"{h.task_id}: {receive(h)}")
        except ValueError as exc:
            print(f"{h.task_id}: rejected at boundary -> {exc}")
