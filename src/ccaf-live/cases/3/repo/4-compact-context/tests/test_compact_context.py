"""C3.4: the coordinator sees summaries, the files hold everything, and the manifest knows what is done.

The replies are scripted, so these tests hold the code: what is sent, what is saved, and what is refused."""

import json
import tempfile
import unittest
from pathlib import Path

from backend import library
from backend.library import DOMAINS, FOOTER, MENU, TOPIC
from claude_env import ScriptedClient, reply, text, tool_use
from coordinator.before import Before
from coordinator.research import Coordinator, agent_tool
from demo import scripted_claude as demo
from session.compact import BUDGET, MAX_KEY_FINDINGS, Work, compact, tokens
from session.manifest import SCHEMA, Manifest
from subagents.research import MAX_CLAIM, research
from subagents.synthesis import write_report


def sent(request: dict) -> str:
    """A request's messages as plain text."""
    return json.dumps(request["messages"], default=vars, ensure_ascii=False)


def coordinators(client: ScriptedClient) -> list[dict]:
    """The coordinator's requests, in order. The subagents' requests are left out."""
    return [r for r in client.requests if any(tool["name"] == "Agent" for tool in r["tools"])]


class SessionTest(unittest.TestCase):
    def setUp(self):
        library.reset()
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)

    def manifest(self, topic: str = TOPIC) -> Manifest:
        return Manifest(self.folder, "s1", topic, DOMAINS)

    def run_one(self, kind: str, domains: list[str], *replies, manifest: Manifest | None = None):
        """One research subagent on its own, with these replies or with the stand-in's."""
        client = ScriptedClient(list(replies) or demo.script())
        return research(client, manifest or self.manifest(), kind, "Find out what is known.", domains), client


class ContextTest(SessionTest):
    def test_before_the_fix_pages_and_thoughts_fill_the_context(self):
        client = ScriptedClient(demo.before())
        team = Before(client, self.manifest())
        team.coordinate()
        last = sent(coordinators(client)[-1])
        self.assertIn(MENU, last)  # a menu, in the context of the one who decides
        self.assertEqual(last.count("One logical qubit takes hundreds"), 4)  # page and finding, both twice
        self.assertEqual(library.read_again(), 2)
        self.assertEqual(team.manifest.open(), ["hybrid protocols"])  # and nobody told the coordinator

    def test_after_the_fix_the_coordinator_gets_no_page_and_no_other_finding(self):
        client = ScriptedClient(demo.after())
        team = Coordinator(client, self.manifest())
        team.coordinate()
        last = sent(coordinators(client)[-1])
        self.assertNotIn(MENU, last)
        self.assertNotIn(FOOTER, last)
        in_files = [f["claim"] for location in team.manifest.locations() for f in team.manifest.read_findings(location)]
        self.assertEqual((len(in_files), sum(claim in last for claim in in_files)), (51, 12))
        self.assertEqual((library.read_again(), team.manifest.open(), team.manifest.gaps()), (0, [], ["hybrid protocols"]))

    def test_the_same_work_takes_a_fraction_of_the_context(self):
        before = Before(ScriptedClient(demo.before()), self.manifest())
        before.coordinate()
        after = Coordinator(ScriptedClient(demo.after()), Manifest(self.folder, "s2", TOPIC, DOMAINS))
        after.coordinate()
        self.assertGreater(before.size(), 3 * after.size())

    def test_a_request_only_adds_to_the_one_before(self):
        client = ScriptedClient(demo.after())
        Coordinator(client, self.manifest()).coordinate()
        requests = coordinators(client)
        for first, second in zip(requests, requests[1:]):
            self.assertEqual(second["messages"][:len(first["messages"])], first["messages"])
            self.assertEqual((first["system"], first["tools"]), (second["system"], second["tools"]))


class HandOverTest(SessionTest):
    def test_the_size_holds_whatever_the_subagent_writes(self):
        page = {"source_url": "https://web.example/" + "x" * 200, "source_type": "news", "publication_date": "2024-01-01"}
        findings = [page | {"id": n, "claim": "y" * MAX_CLAIM, "domain": DOMAINS[n % 8]} for n in range(1, 60)]
        work = Work(list(DOMAINS), {d: [page["source_url"], "not used"] for d in DOMAINS}, findings, "max_tokens")
        output = compact(work, "projects/s1/web-search-1_findings_full.json", list(range(1, 60)), "Do this next. " * 500)
        self.assertLessEqual(tokens(output), BUDGET)
        self.assertEqual(output["summary"]["total_findings"], 59)  # the coordinator knows that there is more

    def test_the_hand_over_fits_the_schema_and_code_counts(self):
        import jsonschema

        schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
        done, _ = self.run_one("web-search", ["fraud detection", "regulatory compliance"])
        jsonschema.Draft7Validator(schema).validate(done.compact_output)
        summary = done.compact_output["summary"]
        self.assertEqual((summary["total_findings"], summary["domains_covered"], summary["domains_uncovered"]),
                         (6, ["fraud detection"], ["regulatory compliance"]))
        self.assertEqual(summary["source_diversity"], {"peer_reviewed_count": 0, "industry_reports_count": 1, "news_count": 1})
        limits = schema["properties"]["findings_compact"]
        self.assertEqual((limits["maxItems"], limits["items"]["properties"]["claim"]["maxLength"]), (MAX_KEY_FINDINGS, MAX_CLAIM))

    def test_a_useless_last_reply_costs_nothing(self):
        claude = demo.script()[0]
        for n, words in enumerate(("", "All done!", '{"key_findings": [99, "1", null]}', '{"key_findings": null, "coordinator_guidance": 7}')):
            last = reply("end_turn", text(words)) if words else reply("end_turn")
            manifest = Manifest(self.folder, f"s{n}", TOPIC, DOMAINS)
            done, _ = self.run_one("web-search", ["fraud detection"], claude, claude, last, manifest=manifest)
            self.assertEqual(done.compact_output["summary"]["total_findings"], 6)
            self.assertEqual(len(done.compact_output["findings_compact"]), MAX_KEY_FINDINGS)  # code took the first ones

    def test_not_searched_and_cut_off_are_not_nothing_found(self):
        lazy = reply("end_turn", text('{"coordinator_guidance": "There is nothing on this.", "key_findings": []}'))
        done, client = self.run_one("web-search", ["fraud detection"], lazy, lazy)
        self.assertIn("Not finished: fraud detection", sent(client.requests[1]))  # it is told once
        self.assertEqual(done.compact_output["summary"]["domains_unfinished"], ["fraud detection"])
        search = reply("tool_use", tool_use("s", "search", {"domain": "risk analysis"}))
        manifest = self.manifest()
        done, _ = self.run_one("web-search", ["risk analysis"], search, reply("max_tokens", text("Norvik")), manifest=manifest)
        summary = done.compact_output["summary"]
        self.assertEqual((summary["domains_uncovered"], summary["domains_unfinished"]), ([], ["risk analysis"]))
        self.assertTrue(done.compact_output["coordinator_guidance"].startswith("Stopped early: max_tokens"))
        self.assertEqual(manifest.refusal("web-search", ["risk analysis"]), "")  # so it may be asked again


class SaveTest(SessionTest):
    def saved(self, *findings, calls=("fraud detection",)):
        """What save_findings answers after these searches, and what is in the file."""
        searches = [tool_use(f"s{n}", "search", {"domain": d}) for n, d in enumerate(calls)]
        save = tool_use("save", "save_findings", {"findings": list(findings)} if findings else {})
        manifest = self.manifest()
        _, client = self.run_one("web-search", ["fraud detection"], reply("tool_use", *searches), reply("tool_use", save),
                                 reply("end_turn"), reply("end_turn"), manifest=manifest)
        result = client.requests[2]["messages"][-1]["content"][0]
        return result, manifest.read_findings(manifest.location("web-search-1"))

    def test_only_a_page_that_was_read_can_be_a_source(self):
        page = library.search("web-search", "fraud detection")[0]
        result, file = self.saved({"claim": "It needed 200 times longer.", "source_url": page["url"]},
                                  {"claim": "Fraud is solved.", "source_url": "https://web.example/invented"},
                                  {"claim": "x" * (MAX_CLAIM + 1), "source_url": page["url"]},
                                  {"claim": None, "source_url": None}, None)
        self.assertEqual([(f["claim"], f["publication_date"], f["source_type"], f["domain"]) for f in file],
                         [("It needed 200 times longer.", "2023-07-19", "industry_report", "fraud detection")])
        self.assertEqual(len(json.loads(result["content"])["not_saved"]), 4)
        self.assertFalse(result["is_error"])

    def test_broken_input_is_an_error_result(self):
        result, file = self.saved(calls=("fraud detection", "error correction", None))  # two searches it may not make
        self.assertTrue(result["is_error"])
        self.assertEqual((file, library.READ.count("https://web.example/a-chip-that-gets-better-as-it-grows")), ([], 0))


class ManifestTest(SessionTest):
    def ask(self, team: Coordinator, **args) -> dict:
        usual = {"subagent_type": "web-search", "prompt": "Go.", "domains": ["fraud detection"]}
        return team.run_call(tool_use("t", "Agent", usual | args))

    def test_the_same_kind_of_subagent_doesnt_look_twice(self):
        team = Coordinator(ScriptedClient(demo.script()), self.manifest())
        self.assertFalse(self.ask(team)["is_error"])
        again = self.ask(team, domains=["error correction", "fraud detection"])  # hidden behind a new one
        self.assertTrue(again["is_error"])
        self.assertIn("web-search-1 has finished fraud detection: 6 findings in projects/s1/web-search-1_", again["content"])
        self.assertFalse(self.ask(team, domains=["regulatory compliance"])["is_error"])
        self.assertTrue(self.ask(team, domains=["regulatory compliance"])["is_error"])  # it looked, and there was nothing
        self.assertFalse(self.ask(team, subagent_type="document-analysis", domains=["regulatory compliance"])["is_error"])
        self.assertEqual(library.read_again(), 0)

    def test_a_broken_call_is_an_error_result(self):
        team = Coordinator(ScriptedClient([]), self.manifest())  # no reply left: a subagent that starts would fail
        for args in ({"domains": None}, {"domains": []}, {"domains": "fraud detection"}, {"domains": ["Fraud"]}, {"domains": [None]},
                     {"domains": list(DOMAINS)}, {"prompt": None}, {"prompt": " "}, {"subagent_type": "synthesis"}):
            self.assertTrue(self.ask(team, **args)["is_error"], args)
        self.assertTrue(team.run_call(tool_use("t", "Agent", None))["is_error"])
        self.assertTrue(team.run_call(tool_use("t", "read_findings", {}))["is_error"])  # the coordinator can't open a file

    def test_a_new_coordinator_goes_on_where_the_old_one_stopped(self):
        Coordinator(ScriptedClient(demo.after()), self.manifest()).coordinate(rounds=demo.CLOSED_AFTER)
        hybrid = ["hybrid protocols"]
        client = ScriptedClient(demo.script(demo.start(("web-search", hybrid), ("document-analysis", hybrid)),
                                            reply("end_turn", text("Done."))))
        team = Coordinator(client, self.manifest())
        first = team.messages[0]["content"]
        self.assertIn("Still open: hybrid protocols", first)
        self.assertIn("web-search-2_findings_full.json", first)
        team.coordinate()
        self.assertEqual((team.manifest.open(), library.read_again()), ([], 0))
        self.assertEqual(list(team.manifest.outputs)[-2:], ["web-search-3", "document-analysis-2"])  # no file is written over

    def test_work_without_its_file_is_done_again(self):
        manifest = self.manifest()
        for domains in (["fraud detection"], ["error correction"], ["regulatory compliance"]):
            self.run_one("web-search", domains, manifest=manifest)
        (self.folder / manifest.location("web-search-1")).unlink()
        (self.folder / manifest.location("web-search-3")).write_text("[", encoding="utf-8")  # a broken file
        again = self.manifest()
        self.assertEqual(list(again.outputs), ["web-search-2"])
        self.assertIn("fraud detection", again.open())
        self.assertEqual((again.count("error correction"), again.next_id("web-search")), (6, "web-search-1"))

    def test_a_manifest_that_cant_be_used_stops_the_run(self):
        self.run_one("web-search", ["fraud detection"])
        with self.assertRaisesRegex(ValueError, "another topic"):
            self.manifest(topic="quantum computing in medicine")
        for broken in ("", "[]", '{"research_topic": "x"}'):
            (self.folder / "projects/s1/subagent_findings_manifest.json").write_text(broken, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Delete the folder"):
                self.manifest()

    def test_the_coordinator_is_reminded_once_of_what_is_open(self):
        client = ScriptedClient([reply("end_turn", text("Done.")), reply("end_turn", text("Really done."))])
        self.assertEqual(Coordinator(client, self.manifest()).coordinate(), "Really done.")
        self.assertIn("portfolio optimization", client.requests[1]["messages"][-1]["content"])


class ReportTest(SessionTest):
    def test_the_report_is_written_from_the_files(self):
        client = ScriptedClient(demo.after())
        team = Coordinator(client, self.manifest())
        team.coordinate()
        size = team.size()
        report = write_report(client, team.manifest)
        self.assertEqual(team.size(), size)  # the findings never reached the coordinator
        self.assertIn("One logical qubit takes hundreds of physical ones.", report["error correction"])
        self.assertNotIn("One logical qubit takes hundreds of physical ones.", str(team.manifest.outputs))
        self.assertEqual(report["hybrid protocols"], "No findings. Searched by web-search-3 and document-analysis-2.")
        page = (self.folder / "projects/s1/report.md").read_text(encoding="utf-8")
        self.assertEqual(page.count("https://"), 17)  # every source

    def test_only_files_of_the_session_can_be_read(self):
        manifest = self.manifest()
        self.run_one("web-search", ["fraud detection"], manifest=manifest)
        (self.folder / ".env").write_text("ANTHROPIC_API_KEY=secret", encoding="utf-8")
        for path in (".env", "projects/s1/../../.env", "projects/s1/subagent_findings_manifest.json", "", None, ["x"]):
            with self.assertRaises(ValueError):
                manifest.read_findings(path)

    def test_a_report_without_reading_is_marked(self):
        manifest = self.manifest()
        self.run_one("web-search", ["fraud detection"], manifest=manifest)
        guess = reply("end_turn", text('{"sections": [{"text": "Fraud is solved.", "domain": "hybrid protocols"}, null]}'))
        client = ScriptedClient([guess, guess])
        report = write_report(client, manifest)
        self.assertIn("Not read yet: projects/s1/web-search-1_findings_full.json", client.requests[1]["messages"][-1]["content"])
        self.assertEqual(report["fraud detection"], "Synthesis wrote no text. (6 findings from 2 sources)")
        self.assertEqual(report["hybrid protocols"], "No findings. Nobody has searched. The research is not finished.")
        self.assertIn("Not read by synthesis", (self.folder / "projects/s1/report.md").read_text(encoding="utf-8"))

    def test_nothing_found_at_all_needs_no_synthesis(self):
        report = write_report(ScriptedClient([]), self.manifest())
        self.assertTrue(all(section.startswith("No findings.") for section in report.values()))


class AgentToolTest(unittest.TestCase):
    def test_the_coordinator_can_only_start_researchers(self):
        fields = agent_tool(DOMAINS)["input_schema"]["properties"]
        self.assertEqual(fields["subagent_type"]["enum"], ["web-search", "document-analysis"])
        self.assertEqual(fields["domains"]["items"]["enum"], list(DOMAINS))


if __name__ == "__main__":
    unittest.main()
