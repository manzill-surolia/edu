"""For batch/pipeline.py: an offline stand-in for client.messages.batches, with a simulated clock.

In the first round two papers are too long, two hit a server error and one runs out of room for its answer.
"""

from datetime import datetime, timedelta
from types import SimpleNamespace

from batch.failures import MAX_CHARS, paper_of
from claude_env import reply, tool_use
from extraction.verify import not_in_source


class ScriptedBatches:
    def __init__(self, papers: list[dict]):
        self.gold = {p["id"]: p["gold"] for p in papers}
        self.batches: list[list[dict]] = []

    def create(self, requests):
        self.batches.append(list(requests))
        return SimpleNamespace(id=f"scripted_batch_{len(self.batches)}")

    def retrieve(self, batch_id):
        start = datetime(2026, 12, 1, 9, 0)
        took = timedelta(minutes=54 if batch_id.endswith("_1") else 18)
        return SimpleNamespace(id=batch_id, processing_status="ended", created_at=start, ended_at=start + took)

    def results(self, batch_id):
        n = int(batch_id.rsplit("_", 1)[1])
        for r in reversed(self.batches[n - 1]):  # another order than they were sent in
            yield SimpleNamespace(custom_id=r["custom_id"], result=self.answer(n, r["custom_id"], r["params"]))

    def answer(self, round_no: int, cid: str, params: dict):
        document = params["messages"][0]["content"]
        if len(document) > MAX_CHARS + 500:  # as if this were over the model's context window
            return self.error("invalid_request_error")
        if round_no == 1 and cid in ("paper-021", "paper-064"):
            return self.error("api_error")
        if round_no == 1 and cid == "paper-033":
            return SimpleNamespace(type="succeeded", message=reply("max_tokens"))
        found = dict(self.gold[paper_of(cid)])
        for field in not_in_source(found, document):  # a part only yields what that part says
            found[field] = [] if field == "cited_works" else None
        return SimpleNamespace(type="succeeded", message=reply("tool_use", tool_use("t", "record_study", found)))

    @staticmethod
    def error(kind: str):
        return SimpleNamespace(type="errored", error=SimpleNamespace(error=SimpleNamespace(type=kind)))
