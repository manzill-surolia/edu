"""S3.6: a restart goes on from the manifest, every citation is checked, and no failure or conflict gets lost."""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import claude_env
from claude_env import ScriptedClient, reply, tool_use
from coordinator import pipeline
from coordinator.pipeline import MAX_FOLLOW_UPS, publish, research_until_covered, run
from demo.lost_connection import COST_TASK, POINTS, RUN_1, RUN_2, as_json
from demo.two_studies import WEB
from sources import library
from state.manifest import Manifest
from subagents.report_writer import with_sources


class PipelineTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name) / "run"

    def test_a_restart_repeats_no_finished_task(self):
        with self.assertRaises(ConnectionError):
            run(ScriptedClient(RUN_1), self.folder)
        self.assertEqual([t["status"] for t in Manifest(self.folder).tasks], ["done", "open", "open"])
        client = ScriptedClient(RUN_2)
        report = run(client, self.folder)
        self.assertNotIn("How much do street trees", str([r["messages"][0] for r in client.requests]))
        self.assertIn("Northfield Climate Lab", report)  # found by run 1

    def test_a_run_for_another_question_is_not_reused(self):
        with self.assertRaises(ConnectionError):
            run(ScriptedClient(RUN_1), self.folder)
        with mock.patch.object(pipeline, "QUESTION", "How do cities handle flooding?"):
            with self.assertRaisesRegex(SystemExit, "another question"):
                run(ScriptedClient(RUN_2), self.folder)

    def test_a_live_run_that_is_cut_off_says_how_to_go_on(self):
        class ConnectionLost(Exception):
            """Stands in for the SDK's errors, which are not Python's ConnectionError."""

        for stop, words in ((ConnectionLost("Connection error."), "Connection error."), (KeyboardInterrupt(), "Ctrl+C")):
            client = SimpleNamespace(messages=SimpleNamespace(create=mock.Mock(side_effect=stop)))
            printed = io.StringIO()
            with (mock.patch.dict("sys.modules", anthropic=SimpleNamespace(APIError=ConnectionLost)),
                  mock.patch.object(claude_env, "LIVE", True), mock.patch.object(claude_env, "get_client", return_value=client),
                  mock.patch.object(pipeline, "PROJECT", self.folder.parent), contextlib.redirect_stdout(printed)):
                pipeline.main()
            self.assertIn(f"[stopped early: {words}] Finished tasks are saved; run it again", printed.getvalue())

    def test_a_gap_becomes_one_new_task(self):
        with self.assertRaises(ConnectionError):
            run(ScriptedClient(RUN_1), self.folder)
        run(ScriptedClient(RUN_2), self.folder)
        self.assertEqual(Manifest(self.folder).tasks[-1], {"id": "T4", **COST_TASK, "status": "done"})

    def test_the_follow_up_rounds_end_and_the_gap_is_kept(self):
        still_open = as_json({"points": POINTS[:1], "gaps": [COST_TASK]})
        nothing = as_json({"findings": []})
        manifest = Manifest(self.folder)
        manifest.add([COST_TASK])
        client = ScriptedClient([nothing, still_open] * (MAX_FOLLOW_UPS + 1))
        self.assertEqual(research_until_covered(client, manifest)[1], [COST_TASK])

    def test_a_task_that_stops_early_is_listed_as_failed(self):
        manifest = Manifest(self.folder)
        manifest.add([COST_TASK])
        client = ScriptedClient([reply("max_tokens"), as_json({"points": [], "gaps": []})])
        research_until_covered(client, manifest)
        self.assertEqual([t["status"] for t in manifest.failed_tasks()], ["failed (max_tokens)"])
        self.assertIn(COST_TASK["prompt"], client.requests[1]["messages"][0]["content"])

    def test_an_unknown_id_and_a_missing_source_are_marked(self):
        sentences = [{"text": "Trees help.", "finding_ids": ["F1", "F9"]}, {"text": "Parks help.", "finding_ids": []}]
        lines, summary = with_sources({"title": "T", "sections": [{"heading": "H", "sentences": sentences}]}, {"F1": WEB[0]})
        self.assertIn("Trees help. [1][UNKNOWN: F9]", lines)
        self.assertIn("Parks help. [NO SOURCE]", lines)
        self.assertEqual(summary, "1 sources, 1 sentence(s) without one, 1 unknown id(s)")

    def research_during_an_outage(self, *found: dict) -> tuple[Manifest, ScriptedClient]:
        """One web-search task whose only search gets no answer. `found` is what the subagent returns all the same."""
        self.addCleanup(library.OUTAGES.clear)
        library.OUTAGES.add("death")
        manifest = Manifest(self.folder)
        manifest.add([{"agent": "web-search", "prompt": "Who dies in a heatwave?"}])
        client = ScriptedClient([reply("tool_use", tool_use("w1", "search_web", {"query": "heat deaths by age"})),
                                 as_json({"findings": found}), as_json({"points": [], "gaps": []}),
                                 as_json({"title": "T", "sections": []})])
        research_until_covered(client, manifest)
        return manifest, client

    def test_a_search_without_an_answer_is_not_saved_as_nothing_found(self):
        manifest, client = self.research_during_an_outage()
        self.assertEqual(manifest.tasks[0]["status"], "failed (timeout)")
        self.assertIn("Who dies in a heatwave?", client.requests[2]["messages"][0]["content"])  # synthesis knows
        report = publish(client, manifest, [], [])
        self.assertIn("T1 failed (timeout): Who dies in a heatwave?", report)
        self.assertNotIn("Nothing known to be missing", report)

    def test_an_unanswered_search_is_reported_next_to_what_was_found(self):
        manifest, client = self.research_during_an_outage(WEB[0])
        self.assertEqual((manifest.tasks[0]["status"], len(manifest.findings())), ("done", 1))
        self.assertIn("heat deaths by age", client.requests[2]["messages"][0]["content"])
        report = publish(client, manifest, [], [])
        self.assertIn("NOT REACHED, the search did not answer: heat deaths by age", report)
        self.assertNotIn("Nothing known to be missing", report)

    def test_conclusions_that_drop_one_side_go_back(self):
        manifest = Manifest(self.folder)
        manifest.add([{"agent": "web-search", "prompt": "Trees?"}])
        one_side = as_json({"points": [{"text": "Trees cool cities by 1.6 °C.", "finding_ids": ["F1"]}], "gaps": []})
        client = ScriptedClient([as_json({"findings": WEB[:2]}), one_side, as_json({"points": POINTS[:1], "gaps": []})])
        self.assertEqual(research_until_covered(client, manifest)[0], POINTS[:1])
        self.assertIn("F1 and F2 disagree", client.requests[2]["messages"][0]["content"])

    def test_a_side_the_writer_drops_is_put_back(self):
        manifest = Manifest(self.folder)
        manifest.add([{"agent": "web-search", "prompt": "Trees?"}])
        manifest.finish(manifest.tasks[0], WEB[:2])
        section = {"heading": "H", "sentences": [{"text": "Trees cool cities by 1.6 °C.", "finding_ids": ["F1"]}]}
        report = publish(ScriptedClient([as_json({"title": "T", "sections": [section]})]), manifest, POINTS[:1], [])
        self.assertIn(f"- {WEB[1]['claim']} ({WEB[1]['source_name']}", report)


if __name__ == "__main__":
    unittest.main()
