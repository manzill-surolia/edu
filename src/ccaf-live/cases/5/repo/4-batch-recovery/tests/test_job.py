"""C5.4: the commands of the jobs, on the pretend API."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from ci.job import output, read_night, recover, save
from demo.pretend_api import PretendAPI
from recovery.batches import first_batch, wait
from tests.helpers import PULLS

SOME = [PULLS[number] for number in (1005, 1012, 1064, 1081)]


class JobTest(unittest.TestCase):
    def setUp(self):
        self.api = PretendAPI({"pr-1012": ["expired", "api_error"]})
        self.first = self.api.messages.batches.create(requests=first_batch(SOME)).id

    def night(self, *ids: str):
        return read_night(self.api, SOME, list(ids), "claude-opus-5-6")

    def test_recover_sends_the_failures_and_next_time_only_what_failed_again(self):
        second = recover(self.api, self.night(self.first))
        self.assertEqual(self.api.sent[-1], ["pr-1012", "pr-1064-chunk-1of3", "pr-1064-chunk-2of3", "pr-1064-chunk-3of3"])
        third = recover(self.api, self.night(self.first, second))
        self.assertEqual(self.api.sent[-1], ["pr-1012"])
        self.assertEqual(recover(self.api, self.night(self.first, second, third)), "")  # only a person is left
        self.assertEqual(len(self.api.sent), 3)

    def test_the_same_id_twice_is_one_try(self):
        self.assertEqual(len(self.night(self.first, self.first).tries["pr-1012"]), 1)

    def test_a_batch_that_has_not_ended_is_not_read(self):
        self.api.messages.batches.retrieve = lambda batch_id: SimpleNamespace(processing_status="in_progress")
        with self.assertRaises(SystemExit):
            self.night(self.first)

    def test_wait_looks_every_minute_and_gives_up_before_the_job_is_stopped(self):
        states = iter(["in_progress", "canceling", "ended"])
        self.api.messages.batches.retrieve = lambda batch_id: SimpleNamespace(processing_status=next(states))
        pauses = []
        wait(self.api, self.first, sleep=pauses.append)
        self.assertEqual(pauses, [60, 60])
        self.api.messages.batches.retrieve = lambda batch_id: SimpleNamespace(processing_status="in_progress")
        with self.assertRaises(TimeoutError):
            wait(self.api, self.first, minutes=3, sleep=pauses.append)

    def test_save_keeps_the_tests_and_names_what_is_open(self):
        second = recover(self.api, self.night(self.first))
        with tempfile.TemporaryDirectory() as folder:
            save(self.night(self.first, second), [self.first, second], Path(folder))
            files = sorted(path.name for path in (Path(folder) / "generated").iterdir())
            note = json.loads((Path(folder) / "batch-metadata" / "night.json").read_text(encoding="utf-8"))
        self.assertEqual(files, ["test_pr_1005.py", *(f"test_pr_1064_chunk_{n}of3.py" for n in (1, 2, 3))])
        self.assertEqual((note["batches"], note["done"], note["next_batch"]), ([self.first, second], 2, ["pr-1012"]))
        self.assertIn("Stop letters in Iceland", note["person"]["1081"])

    def test_the_id_reaches_the_next_job(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch("builtins.print"):
            path = Path(folder) / "output"
            with mock.patch.dict(os.environ, {"GITHUB_OUTPUT": str(path)}):
                output("batch_id", "msgbatch_1")
            self.assertEqual(path.read_text(encoding="utf-8"), "batch_id=msgbatch_1\n")


if __name__ == "__main__":
    unittest.main()
