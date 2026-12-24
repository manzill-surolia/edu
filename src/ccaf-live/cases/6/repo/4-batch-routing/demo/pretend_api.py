"""For routing/day.py and the tests: a stand-in for the Messages API and the Message Batches API, with a clock of its own.

It answers from claims/labels.json, but gives only the values that are in the text the code really sent. So a part of a
document gets the values of that part, and a result that is matched to the wrong claim shows. Two rules are like the real
API: a request that is too long is refused, and so is an image type that Claude doesn't read. The limit is much lower here,
so that a short file can show it. The words of the messages are ours. Run with --live to see what the real API does."""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from types import SimpleNamespace

from claims.reader import read_labels
from claude_env import get_client, reply, text, tool_use

LONGEST = 5_000  # characters in one request. The real limit is the context window of the model
IMAGE_TYPES = ("image/jpeg", "image/png", "image/gif", "image/webp")
CALL_SECONDS = 3  # the case study: 2 to 5 seconds for each claim
MINUTES = 50  # made up. A real batch takes minutes or hours, and 24 hours at most
FAULTS = {"CLM-4105": "expired", "CLM-4106": "only text"}  # custom_id -> what goes wrong the first time, in a batch


class PretendClock:
    """Monday, 07:00. It moves only when somebody waits."""

    def __init__(self):
        self.time = datetime(2026, 3, 9, 7, 0)

    def now(self) -> datetime:
        return self.time

    def sleep(self, seconds: float) -> None:
        self.time += timedelta(seconds=seconds)


class ApiError(Exception):
    """In the shape of the SDK's errors: .type is the error's type, .api_message its text."""

    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.type, self.api_message, self.request = kind, message, None


class PretendApi:
    def __init__(self, clock: PretendClock, faults: dict[str, str], minutes: float):
        self.clock, self.faults, self.minutes, self.labels = clock, dict(faults), minutes, read_labels()
        self.batches: list[list[dict]] = []  # the requests of each batch, so a test can look at them
        self.ends: list[datetime] = []

    def answer(self, **request):
        """What messages.create() does: a reply, or an error."""
        blocks = request["messages"][0]["content"]
        if any(b["type"] == "image" and b["source"]["media_type"] not in IMAGE_TYPES for b in blocks):
            raise ApiError("invalid_request_error", "image/tiff is not supported")
        if blocks[0]["type"] == "image":
            return reply("end_turn", text("The stand-in can't read images. Real Claude can."))
        document = blocks[0]["text"]
        if len(document) > LONGEST:
            raise ApiError("invalid_request_error", "prompt is too long")
        truth = self.labels[re.search(r"CLM-\d+", document)[0]]
        day = datetime.fromisoformat(truth["loss_date"])
        there = {"policy_number": truth["policy_number"] in document, "amount_claimed": f"${truth['amount_claimed']:,.2f}" in document,
                 "loss_date": f"{day:%B} {day.day}, {day.year}" in document}
        there["loss_type"] = there["loss_date"]  # the sentence with the date also says what happened
        return reply("tool_use", tool_use("t1", "extract_claim", {name: truth[name] if there[name] else None for name in truth}))

    def answer_now(self, **request):
        self.clock.sleep(CALL_SECONDS)
        return self.answer(**request)

    def create(self, requests: list[dict]) -> SimpleNamespace:
        self.batches.append(list(requests))
        self.ends.append(self.clock.now() + timedelta(minutes=self.minutes))
        return SimpleNamespace(id=f"batch-{len(self.batches)}", processing_status="in_progress")

    def retrieve(self, batch_id: str) -> SimpleNamespace:
        ended = self.clock.now() >= self.ends[int(batch_id.split("-")[1]) - 1]
        return SimpleNamespace(id=batch_id, processing_status="ended" if ended else "in_progress")

    def results(self, batch_id: str):
        """In another order than they were sent, as it can happen with a real batch."""
        for request in reversed(self.batches[int(batch_id.split("-")[1]) - 1]):
            yield SimpleNamespace(custom_id=request["custom_id"], result=self.result(**request))

    def result(self, custom_id: str, params: dict) -> SimpleNamespace:
        fault = self.faults.pop(custom_id, "")
        if fault in ("expired", "canceled"):
            return SimpleNamespace(type=fault)
        if fault == "only text":
            return SimpleNamespace(type="succeeded", message=reply("end_turn", text("This is a claim for two stolen laptops.")))
        try:
            return SimpleNamespace(type="succeeded", message=self.answer(**params))
        except ApiError as error:
            return SimpleNamespace(type="errored", error=SimpleNamespace(
                type="error", error=SimpleNamespace(type=error.type, message=error.api_message)))


def pretend(faults: dict[str, str] | None = None, minutes: float = MINUTES):
    """(a client with both APIs, its clock). `minutes` is how long a batch takes."""
    clock = PretendClock()
    api = PretendApi(clock, faults or {}, minutes)
    client = get_client([api.answer_now] * 50)
    client.messages.batches = api
    return client, clock
