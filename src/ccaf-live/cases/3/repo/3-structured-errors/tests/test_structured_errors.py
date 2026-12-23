"""C3.3: a failed search never looks like an empty one, and every gap in the report has its reason."""

import json
import unittest
from unittest import mock

import jsonschema

from backend import sources
from claude_env import ScriptedClient, reply, text, tool_use
from coordinator import before
from coordinator.gaps import TO_DO, Section, notes, why
from coordinator.recovery import read_decision
from coordinator.research import Research
from demo.scripted_claude import QUESTION, SCRIPT, scripted_claude
from subagents.runner import run_subagent, system_prompt
from subagents.search import SCHEMA, call_tool, run_search, structured_error

ALL = list(sources.YEARS)


def search_call(source="register", first=2020, last=2024):
    return tool_use("s1", "search_documents", {"source": source, "first_year": first, "last_year": last})


def subagent(section: str, *replies):
    return run_subagent(ScriptedClient(list(replies)), section, "Read your section.")


class SearchTest(unittest.TestCase):
    def test_a_timeout_keeps_what_arrived_and_names_what_did_not(self):
        search = run_search("guidance", "register", ALL)
        self.assertEqual([d["id"] for d in search.documents], ["G-20", "G-21"])
        self.assertEqual((search.error["error_type"], search.error["is_retryable"]), ("timeout", True))
        self.assertEqual(search.error["years_not_reached"], [2022, 2023, 2024])
        self.assertEqual(search.error["attempted_query"], "guidance in the register, 2020-2024")

    def test_an_answered_search_without_documents_is_no_error(self):
        search, result = call_tool("payments", "search_documents", {"source": "register", "first_year": 2020, "last_year": 2024})
        self.assertEqual((search.error, search.missing), (None, []))
        self.assertEqual(result, {"isError": False, "documents": []})

    def test_a_refusal_and_a_missing_file_are_not_retryable(self):
        refused, no_file = run_search("inspections", "register", ALL), run_search("inspections", "portal", ALL)
        self.assertEqual((refused.error["error_type"], refused.error["is_retryable"]), ("access_denied", False))
        self.assertEqual((no_file.error["error_type"], no_file.error["is_retryable"]), ("not_found", False))
        self.assertEqual(no_file.missing, [2024])

    def test_a_source_that_never_had_the_subject_is_an_error(self):
        search = run_search("guidance", "portal", ALL)  # an empty answer would read as "no guidance was published"
        self.assertEqual((search.error["error_type"], search.missing), ("not_found", ALL))

    def test_a_short_failure_is_solved_in_the_search(self):
        with mock.patch.dict(sources.SLOW, {("register", "guidance", 2022): 22}):  # the second try goes on where the first one stopped
            search = run_search("guidance", "register", ALL)
        self.assertIsNone(search.error)
        self.assertEqual(len(search.documents), 5)

    def test_a_lost_connection_has_the_same_fields(self):
        for words in ("the register hung up on us", "reset", ""):  # a library often says no more than that
            with mock.patch.object(sources, "read", side_effect=ConnectionError(words)):
                error = run_search("guidance", "register", ALL).error
            self.assertEqual((error["error_type"], error["is_retryable"]), ("service_unavailable", True))
            self.assertIn("register", error["failure_description"])

    def test_a_wrong_call_comes_back_as_an_error(self):
        good = {"source": "register", "first_year": 2020, "last_year": 2024}
        for bad in (None, {}, good | {"source": None}, good | {"source": ["register"]}, good | {"source": "library"},
                    good | {"first_year": "2020"}, good | {"last_year": None}, good | {"first_year": 2024, "last_year": 2020}):
            search, result = call_tool("guidance", "search_documents", bad)
            self.assertIsNone(search)
            self.assertEqual((result["isError"], result["error_type"]), (True, "invalid_input"))
        self.assertTrue(call_tool("guidance", "delete_documents", good)[1]["isError"])

    def test_a_bare_status_is_not_an_error_in_our_format(self):
        for bare in ({"isError": True, "error_type": "timeout"}, {"status": "success", "documents": []}):
            with self.assertRaises(jsonschema.ValidationError):
                jsonschema.validate(bare, SCHEMA)
        with self.assertRaises(jsonschema.ValidationError):
            structured_error("timeout", "unavailable", run_search("guidance", "register", ALL), retryable=True)
        self.assertEqual(set(SCHEMA["properties"]["error_type"]["enum"]), set(TO_DO))


class HandOverTest(unittest.TestCase):
    def test_a_subagent_cannot_hide_a_failure(self):
        done = subagent("inspections", reply("tool_use", search_call()), reply("end_turn", text("There were no inspections.")))
        self.assertEqual(done.as_result()["error_type"], "access_denied")
        self.assertEqual(done.findings, "")  # no document is behind that sentence

    def test_findings_and_error_travel_together(self):
        done = subagent("guidance", reply("tool_use", search_call()), reply("end_turn", text("Changes need a name (G-20).")))
        result = done.as_result()
        self.assertTrue(result["isError"])
        self.assertEqual(result["findings"], "Changes need a name (G-20).")
        self.assertEqual(len(result["partial_results"]), 2)

    def test_an_answer_without_a_search_is_an_error(self):
        done = subagent("payments", reply("end_turn", text("I remember that there are no rules.")))
        self.assertTrue(done.as_result()["isError"])
        self.assertEqual(done.findings, "")

    def test_a_cut_off_subagent_leaves_a_gap(self):
        for section, kind, again in (("payments", "resource_exhausted", True), ("inspections", "access_denied", False)):
            done = subagent(section, reply("tool_use", search_call()), reply("max_tokens", text("The docu")))
            self.assertEqual((done.error["error_type"], done.error["is_retryable"]), (kind, again))
            self.assertEqual(done.error["years_not_reached"], ALL)

    def test_an_empty_reply_is_asked_again(self):
        done = subagent("payments", reply("tool_use", search_call()), reply("end_turn"), reply("end_turn", text("Nothing published.")))
        self.assertFalse(done.as_result()["isError"])

    def test_a_later_search_solves_a_failure(self):
        done = subagent("inspections", reply("tool_use", search_call(last=2023)), reply("tool_use", search_call("portal", last=2023)),
                        reply("end_turn", text("3 of 4 passed (P-21).")))
        self.assertIsNone(done.error)


class RecoveryTest(unittest.TestCase):
    def decide(self, action: str, where: tuple | None = None, *searches: tuple, section: str = "guidance") -> str:
        """What code says to a decision after these searches. "" means that it is carried out."""
        made = Section(section, searches=[run_search(section, source, years) for source, years in searches])
        names = ("source", "first_year", "last_year")
        args = {"subagent_id": section, "recovery_action": action, "recovery_parameters": dict(zip(names, where)) if where else None}
        try:
            read_decision(args, {section: made})
        except ValueError as problem:
            return str(problem)
        return ""

    def test_a_narrower_search_is_allowed_and_the_same_one_is_not(self):
        first = ("register", ALL)
        self.assertEqual(self.decide("retry_with_modification", ("register", 2023, 2024), first), "")
        self.assertIn("failed on these years", self.decide("retry_with_modification", ("register", 2020, 2024), first))

    def test_a_source_that_said_no_is_not_asked_again(self):
        for action in ("retry_with_modification", "use_alternative_source"):  # whatever Claude calls it
            said = self.decide(action, ("register", 2024, 2024), ("register", ALL), section="inspections")
            self.assertIn("is_retryable is false", said)

    def test_there_is_a_limit(self):
        tries = [("register", ALL), ("register", [2022, 2023, 2024]), ("register", [2022, 2023]), ("register", [2022])]
        self.assertIn("4 searches were made", self.decide("retry_with_modification", ("register", 2023, 2023), *tries))
        self.assertEqual(self.decide("escalate", None, *tries), "")

    def test_no_decision_without_a_reason_for_it(self):
        self.assertIn("no hand-over yet", self.decide("escalate"))
        again = ("register", 2020, 2020)
        self.assertIn("nothing is missing", self.decide("retry_with_modification", again, ("register", ALL), section="payments"))
        self.assertIn("no document", self.decide("proceed_with_partial", None, ("register", ALL), section="inspections"))
        self.assertIn("source must be", self.decide("retry_with_modification", None, ("register", ALL)))

    def test_broken_input_is_answered_not_raised(self):
        research = Research(ScriptedClient([]), QUESTION)
        for name in ("Agent", "handle_subagent_error", "publish"):
            for args in (None, {}, {"section": None, "prompt": None}, {"subagent_id": ["guidance"], "recovery_action": None}):
                self.assertTrue(research.run_call(tool_use("x", name, args))["is_error"])


class ReportTest(unittest.TestCase):
    def run_team(self, *replies) -> tuple[Research, dict, ScriptedClient]:
        client = ScriptedClient(list(replies) or SCRIPT)
        research = Research(client, QUESTION)
        research.coordinate()
        return research, research.write(), client

    def test_before_the_fix_three_results_look_the_same(self):
        results, _ = before.run(ScriptedClient(SCRIPT), QUESTION)
        self.assertEqual([r for r in results.values()], [{"status": "success", "documents": []}] * 3)
        self.assertEqual(len(before.LOG_FILE), 2)  # and only two of them failed

    def test_the_coordinator_gets_three_different_results(self):
        _, _, client = self.run_team()
        results = client.requests[0]["messages"][2]["content"]  # its first reply started three subagents
        self.assertEqual([r["is_error"] for r in results], [True, False, True])
        guidance, payments, inspections = (json.loads(r["content"]) for r in results)
        self.assertEqual((guidance["error_type"], inspections["error_type"]), ("timeout", "access_denied"))
        self.assertTrue(guidance["retry_suggestions"] and guidance["partial_results"] and guidance["findings"])
        self.assertEqual((payments["documents"], payments["still_missing"]), ([], []))

    def test_the_prompts_are_sent_without_their_comments(self):
        for name in ("research-coordinator", "document-analysis", "synthesis"):
            self.assertTrue(system_prompt(name).startswith("You "))
            self.assertNotIn("C3.3", system_prompt(name))

    def test_after_the_fix_each_section_says_what_happened(self):
        _, report, _ = self.run_team()
        self.assertIn("GAP 2022: timeout (register 2020-2024)", report["guidance"])
        self.assertIn("GAP 2024: access_denied (register 2020-2024); not_found (portal 2020-2024)", report["inspections"])
        self.assertFalse([line for line in report["payments"] if "GAP" in line])
        self.assertIn("Answered by the register: 2020-2024 (nothing published)", report["payments"])

    def test_the_gap_stays_whatever_synthesis_writes(self):
        def smooth(**request):
            if "output_config" in request:
                return reply("end_turn", text(json.dumps({name: "All rules are covered." for name in sources.SECTIONS})))
            return scripted_claude(**request)
        for writer in (smooth, lambda **r: reply("refusal") if "output_config" in r else scripted_claude(**r)):
            _, report, _ = self.run_team(*[writer] * 40)
            self.assertTrue([line for line in report["guidance"] if line.startswith("GAP 2022")])
            self.assertIn("Read, but not in the text: G-20, G-21, G-23, G-24", report["guidance"])

    def test_the_records_answer_a_later_question(self):
        research, _, _ = self.run_team()
        self.assertIn("not reached: the register had not finished 2022", why(research.sections["guidance"], 2022))
        self.assertEqual(why(research.sections["guidance"], 2023), "read: G-23")
        self.assertEqual(why(research.sections["payments"], 2022), "nothing published, says the register")
        self.assertEqual(why(research.sections["inspections"], 2022), "nothing published, says the portal")

    def test_a_coordinator_that_stops_early_is_asked_once_and_leaves_gaps(self):
        research, report, client = self.run_team(*[reply("end_turn", text("Done."))] * 3)
        self.assertIn("Not finished: guidance, payments, inspections", str(client.requests[1]["messages"]))
        self.assertIn("GAP 2020-2024: nobody searched", report["payments"])
        self.assertEqual(why(research.sections["payments"], 2020), "not reached: nobody searched")

    def test_the_same_document_counts_once(self):
        section = Section("guidance", searches=[run_search("guidance", "register", y) for y in ([2020, 2021], [2021])])
        self.assertEqual([d["id"] for d in section.documents], ["G-20", "G-21"])
        self.assertEqual(notes(section, "...(G-20)...(G-21)")[0], "Answered by the register: 2020-2021 (G-20, G-21)")


if __name__ == "__main__":
    unittest.main()
