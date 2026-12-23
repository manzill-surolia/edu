"""D1.3: a subagent knows only its prompt, starts only through Agent, and its findings travel as fields to the writer."""

import json
import unittest

from backend import store
from claude_env import ScriptedClient, reply, text, tool_use
from demo.approval_request import SCRIPT
from subagents import old_team
from subagents.approval_note import SYSTEM, NoteDesk, request_for, result_of
from subagents.definitions import NOTE_TEAM, RESEARCHERS
from subagents.findings import FIELDS, left_out, read_findings, traced
from tools.claim_tools import read_result

CLAIM = "CL-303"
FINDING = {"claim": "The roof was renewed in 2015.", "evidence": "roof_renewed: 2015", "source": "building file of P-22",
           "date": None, "confidence": "high"}


def asked(client: ScriptedClient, system: str) -> list[dict]:
    """The requests that went out with this system prompt."""
    return [r for r in client.requests if r["system"] == system]


def agent(number: int, name: str, prompt: str):
    return tool_use(f"t{number}", "Agent", {"subagent_type": name, "description": "a test", "prompt": prompt})


class SubagentsTest(unittest.TestCase):
    def setUp(self):
        store.reset()
        self.client = ScriptedClient(SCRIPT)
        self.desk = NoteDesk(self.client, CLAIM)

    def test_a_subagent_starts_with_its_prompt_and_nothing_else(self):
        self.desk.write()
        for name, who in NOTE_TEAM.items():
            first = asked(self.client, who.prompt)[0]["messages"][0]
            self.assertEqual(first, {"role": "user", "content": self.desk.prompts[name]})
            self.assertNotIn(request_for(CLAIM).splitlines()[0], first["content"])  # what the coordinator was asked
        self.assertNotIn("IN-41", self.desk.prompts["shop-check"])  # found by another subagent

    def test_the_coordinator_can_start_nobody_without_the_agent_tool(self):
        desk = NoteDesk(self.client, CLAIM, allowed_tools=("hand_to_person",))
        desk.write()
        self.assertEqual((desk.prompts, store.NOTES), ({}, {}))
        self.assertIn("Agent is not allowed", store.outcome(CLAIM))

    def test_only_the_coordinator_can_start_a_subagent(self):
        for who in NOTE_TEAM.values():
            self.assertNotIn("Agent", who.tools)
        self.assertEqual(NOTE_TEAM["note-writer"].tools, ("file_note",))

    def test_a_call_outside_the_own_definition_is_refused(self):
        searched = self.desk.subagent_tool(NOTE_TEAM["note-writer"], "search_incidents", {"damage": "storm", "area": "Harbour"})
        filed = self.desk.subagent_tool(NOTE_TEAM["shop-check"], "file_note", {"points": [{"text": "All fine."}]})
        self.assertEqual((searched["isError"], filed["isError"], store.NOTES), (True, True, {}))

    def test_three_researchers_share_one_reply_and_one_result_message(self):
        self.desk.write()
        self.assertEqual(self.desk.replies, [RESEARCHERS, ["note-writer"]])
        _, wanted, results = asked(self.client, SYSTEM)[-1]["messages"][:3]
        self.assertEqual([r["tool_use_id"] for r in results["content"]], [call.id for call in wanted["content"]])
        self.assertEqual([read_result(r["content"])["subagent"] for r in results["content"]], RESEARCHERS)

    def test_every_finding_reaches_the_writer_with_its_fields(self):
        self.desk.write()
        self.assertEqual({tuple(f) for f in self.desk.findings}, {FIELDS})
        self.assertEqual((len(self.desk.findings), left_out(self.desk.findings, self.desk.prompts["note-writer"])), (6, []))

    def test_the_writer_does_not_start_while_a_finding_is_missing(self):
        warning = FINDING | {"claim": "The shop was warned.", "source": "trade register", "date": "2021-05-10"}
        self.desk.findings = [FINDING, warning]
        without_the_date = json.dumps(self.desk.findings).replace("2021-05-10", "some time ago")
        refused = self.desk.start("note-writer", without_the_date)
        self.assertTrue(refused["isError"])
        self.assertIn("2021-05-10", read_result(refused["content"])["error"])  # it says which one
        self.assertEqual((self.client.requests, self.desk.prompts), ([], {}))
        self.assertFalse(self.desk.start("note-writer", self.prompt_with(self.desk.findings))["isError"])

    def prompt_with(self, findings: list[dict]) -> str:
        return f"{request_for(CLAIM)}\n\nWrite the approval note from these findings:\n{json.dumps(findings)}"

    def test_the_writer_cannot_share_a_reply_with_the_researchers(self):
        prompt = request_for(CLAIM)
        client = ScriptedClient([reply("tool_use", agent(1, "note-writer", prompt), agent(2, "shop-check", prompt)),
                                 *SCRIPT[:2], reply("end_turn", text("I could not go on."))])
        desk = NoteDesk(client, CLAIM)
        desk.write()
        results = asked(client, SYSTEM)[1]["messages"][2]["content"]
        self.assertEqual([r["is_error"] for r in results], [True, False])
        self.assertEqual(result_of(CLAIM), "with a person (no approval note: end_turn)")

    def test_sentences_or_a_finding_without_a_source_are_not_accepted(self):
        good = json.dumps({"findings": [FINDING], "not_covered": ""})
        self.assertEqual(read_findings(f"Here it is:\n```json\n{good}\n```")["findings"], [FINDING])
        bad = ["14 roofs were damaged (city register).", good.replace('"source"', '"where"'),
               json.dumps({"findings": [FINDING | {"source": ""}]}), "", json.dumps({"findings": ["The roof is new."]})]
        for message in bad:
            with self.assertRaises(ValueError):
                read_findings(message)
        self.assertEqual(read_result(self.desk.as_fields("shop-check", bad[0])["content"])["errorCategory"], "format")

    def test_the_note_says_which_points_lead_back_to_a_finding(self):
        self.desk.write()
        self.assertEqual(result_of(CLAIM), "a note with 6 points, 6 with a source")
        dates = [p["date"] for p in store.NOTES[CLAIM]["points"] if "Hale" in p["text"]]
        self.assertEqual(dates, ["2021-05-10", "2026-10-02"])  # the warning is old, the passed check is new
        self.assertTrue(traced({"source": FINDING["source"], "date": None}, [FINDING]))
        self.assertFalse(traced({"source": "roof inspection of 2025", "date": None}, [FINDING]))
        self.assertFalse(traced({"source": None, "date": None}, [FINDING]))

    def test_a_writer_that_files_nothing_has_failed(self):
        client = ScriptedClient([reply("end_turn", text("The note is filed."))])
        desk = NoteDesk(client, CLAIM)
        desk.findings = [FINDING]
        result = desk.start("note-writer", self.prompt_with(desk.findings))
        self.assertEqual(read_result(result["content"])["errorCategory"], "unfinished")

    def test_the_first_versions_make_notes_nobody_can_check(self):
        self.assertIn("0 subagents started", old_team.agent_tool_missing(self.client, CLAIM))
        store.reset()
        self.assertIn("4 subagents in 4 replies", old_team.nothing_passed_on(self.client, CLAIM))
        self.assertEqual(result_of(CLAIM), "a note with 1 point, 0 with a source")
        store.reset()
        old_team.retold_in_sentences(self.client, CLAIM)
        self.assertEqual(result_of(CLAIM), "a note with 6 points, 0 with a source")

    def test_a_note_counts_when_the_writer_files_it_and_says_nothing(self):
        point = {"text": "The roof was renewed in 2015.", "source": FINDING["source"], "date": None}
        desk = NoteDesk(ScriptedClient([reply("tool_use", tool_use("t1", "file_note", {"points": [point]})), reply("end_turn")]), CLAIM)
        desk.findings = [FINDING]
        result = desk.call_tool("Agent", {"subagent_type": "note-writer", "prompt": json.dumps(FINDING)})
        self.assertEqual((result["isError"], result_of(CLAIM)), (False, "a note with 1 point, 1 with a source"))

    def test_bad_inputs_come_back_as_errors(self):
        for bad in (None, " ", ["x"], 7):
            self.assertTrue(self.desk.call_tool("Agent", {"subagent_type": "shop-check", "prompt": bad})["isError"], bad)
            self.assertTrue(self.desk.call_tool("Agent", {"subagent_type": bad, "prompt": "Check the shop."})["isError"], bad)
            self.assertTrue(self.desk.call_tool("hand_to_person", {"reason": bad})["isError"], bad)
            self.assertTrue(self.desk.subagent_tool(NOTE_TEAM["note-writer"], "file_note", {"points": [{"text": bad}]})["isError"], bad)
        self.assertEqual((self.client.requests, store.HANDOVERS, store.NOTES), ([], [], {}))


if __name__ == "__main__":
    unittest.main()
