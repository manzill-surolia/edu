"""
A stand-in for client.messages.batches, used by S6.5 without --live. Same calls and same result shapes as the SDK.

You give it one dict per batch: custom_id -> what happened to that request.
"""

from __future__ import annotations

from types import SimpleNamespace

from claude_env import reply, tool_use


def succeeded(record: dict | None = None, stop_reason: str = "tool_use") -> SimpleNamespace:
    blocks = [tool_use("t1", "record_document", record)] if record else []
    return SimpleNamespace(type="succeeded", message=reply(stop_reason, *blocks))


def errored(kind: str, message: str) -> SimpleNamespace:
    # The details sit two levels down: result.error is the response, result.error.error the error itself.
    return SimpleNamespace(type="errored", error=SimpleNamespace(error=SimpleNamespace(type=kind, message=message)))


def expired() -> SimpleNamespace:
    return SimpleNamespace(type="expired")


class ScriptedBatches:
    def __init__(self, rounds: list[dict]):
        self._rounds = iter(rounds)
        self._batches: dict[str, list] = {}

    def create(self, requests: list[dict]) -> SimpleNamespace:
        outcomes = next(self._rounds)
        batch_id = f"batch_{len(self._batches) + 1}"
        # Reversed on purpose: real results can come back in any order.
        self._batches[batch_id] = [SimpleNamespace(custom_id=r["custom_id"], result=outcomes[r["custom_id"]])
                                   for r in reversed(requests)]
        return SimpleNamespace(id=batch_id, processing_status="in_progress")

    def retrieve(self, batch_id: str) -> SimpleNamespace:
        return SimpleNamespace(id=batch_id, processing_status="ended")

    def results(self, batch_id: str):
        return iter(self._batches[batch_id])
