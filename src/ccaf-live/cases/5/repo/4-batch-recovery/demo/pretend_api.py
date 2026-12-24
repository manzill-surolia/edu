"""A pretend Claude API for recovery/run.py and the tests: count_tokens and the Message Batches API.

It has the calls and the result shapes of the SDK. What it checks is real: an input over the window and an empty text
block come back as errors, each time. TROUBLE says which other requests go wrong, with the numbers of the case study."""

from __future__ import annotations

import json
import re
import zlib
from types import SimpleNamespace

from claude_env import reply, text

WINDOW = 4000  # tokens. Claude's own window is much larger; this one is small so that the files stay readable

# custom_id: what goes wrong the first time, the second time ...
TROUBLE = {
    "pr-1012": ["overloaded_error"], "pr-1047": ["api_error"], "pr-1077": ["overloaded_error"], "pr-1138": ["overloaded_error"],
    "pr-1164": ["api_error", "api_error"],
    "pr-1104-chunk-2of3": ["max_tokens"],
}
SMALL_NIGHT = (1008, 1012, 1016, 1051, 1064, 1081, 1093, 1126, 1158, 1190)  # for --live: 3 of these 10 fail


def characters(params: dict) -> int:
    return len(params["system"]) + sum(len(block["text"]) for m in params["messages"] for block in m["content"])


def answer(params: dict) -> str:
    """The test file of a pretend Claude: it tests every function it sees, and always calls its class PricesTest."""
    about, source = (block["text"] for block in params["messages"][0]["content"])
    module = re.search(r"^Import from: (\S+)", about, re.M)[1]
    names = re.findall(r"^def ([a-z]\w*)\(", source, re.M)
    tests = [f"    def test_{name}(self):\n        self.assertGreater({name}(2), {name}(1))\n"
             f"        self.assertRaises(ValueError, {name}, 0)\n" for name in names]
    code = f"import unittest\n\nfrom {module} import {', '.join(names)}\n\n\nclass PricesTest(unittest.TestCase):\n"
    return json.dumps({"code": code + "\n".join(tests)})


class BadRequest(Exception):
    """Like the SDK's BadRequestError."""
    status_code = 400


class PretendAPI:
    def __init__(self, trouble: dict[str, list[str]] | None = None, window: int = WINDOW):
        self.window = window
        self.batches: dict[str, list] = {}  # batch id: its results
        self.sent: list[list[str]] = []  # the custom_ids of every batch
        self._trouble = {unit: list(kinds) for unit, kinds in (trouble or {}).items()}
        calls = SimpleNamespace(create=self._create, retrieve=self._retrieve, results=lambda batch_id: iter(self.batches[batch_id]))
        self.messages = SimpleNamespace(count_tokens=self._count_tokens, batches=calls)
        self.models = SimpleNamespace(retrieve=lambda model: SimpleNamespace(id=model, max_input_tokens=self.window))

    def _count_tokens(self, **params) -> SimpleNamespace:
        if not all(block["text"] for block in params["messages"][0]["content"]):
            raise BadRequest("text blocks must be non-empty")
        return SimpleNamespace(input_tokens=characters(params) // 4)  # a rough stand-in for the real count

    def _create(self, requests: list[dict]) -> SimpleNamespace:
        ids = [request["custom_id"] for request in requests]
        if not ids or len(set(ids)) < len(ids) or not all(re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", unit) for unit in ids):
            raise BadRequest("requests: at least one, and a valid, different custom_id for each")
        entries = [SimpleNamespace(custom_id=r["custom_id"], result=self._result(r["custom_id"], r["params"])) for r in requests]
        self.sent.append(ids)
        batch_id = f"msgbatch_pretend_{len(self.sent)}"
        self.batches[batch_id] = sorted(entries, key=lambda entry: zlib.crc32(entry.custom_id.encode()))  # any order
        return SimpleNamespace(id=batch_id, processing_status="in_progress")

    def _retrieve(self, batch_id: str) -> SimpleNamespace:
        kinds = [entry.result.type for entry in self.batches[batch_id]]
        counts = {kind: kinds.count(kind) for kind in ("succeeded", "errored", "canceled", "expired")}
        return SimpleNamespace(id=batch_id, processing_status="ended", request_counts=SimpleNamespace(processing=0, **counts))

    def _result(self, unit: str, params: dict) -> SimpleNamespace:
        try:
            tokens = self._count_tokens(**params).input_tokens
        except BadRequest as error:
            return errored("invalid_request_error", str(error))
        if tokens > self.window:
            return errored("invalid_request_error", f"prompt is too long: {tokens} tokens > {self.window} maximum")
        kind = self._trouble[unit].pop(0) if self._trouble.get(unit) else ""
        if kind in ("expired", "canceled"):
            return SimpleNamespace(type=kind)
        if kind.endswith("_error"):
            return errored(kind, "the server could not do this now")
        whole = answer(params)
        return succeeded(whole[:len(whole) // 2] if kind else whole, kind or "end_turn")


def succeeded(value: str, stop_reason: str = "end_turn") -> SimpleNamespace:
    return SimpleNamespace(type="succeeded", message=reply(stop_reason, text(value)))


def errored(kind: str, message: str) -> SimpleNamespace:
    """The kind of error sits two levels down: result.error is the response, result.error.error the error in it."""
    return SimpleNamespace(type="errored", error=SimpleNamespace(type="error", error=SimpleNamespace(type=kind, message=message)))
