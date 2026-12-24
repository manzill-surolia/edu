"""Judge first, start only who is needed, brief with one claim, and send back a failure that can be acted on."""

import json
import unittest

from backend import store
from claude_env import ScriptedClient, reply, text, tool_use
from coordinator import old_desk
from coordinator.brief import Case, claims_in, made_from, write_brief
from coordinator.risk_desk import SYSTEM, RiskDesk
from coordinator.team import TEAM, run_subagent
from demo.risk_queue import QUEUE, SCRIPT
from tools import risk_tools
from tools.claim_tools import read_result


def sent_to(client: ScriptedClient, subagent: str) -> list[str]:
    """The first message of every run of this subagent, as it was really sent."""
    runs = {id(r["messages"]): r["messages"] for r in client.requests if r["system"] == TEAM[subagent].prompt}
    return [messages[0]["content"] for messages in runs.values()]


def errors_seen(client: ScriptedClient) -> list[dict]:
    """The failures in the coordinator's last request."""
    last = [r for r in client.requests if r["system"] == SYSTEM][-1]
    # Each tool result that failed, read with read_result(), from the user messages that hold results.
    failures = []
    for m in last["messages"]:
        if m["role"] == "user" and isinstance(m["content"], list):
            for part in m["content"]:
                if part["is_error"]:
                    failures.append(read_result(part["content"]))
    return failures


class CoordinatorTest(unittest.TestCase):
    def setUp(self):
        store.reset()
        self.client = ScriptedClient(SCRIPT)
        self.desk = RiskDesk(self.client)

    def test_a_routine_claim_starts_no_search(self):
        self.assertEqual(self.desk.assess("CL-301").started, ["policy-analysis", "synthesis"])
        self.assertEqual(sent_to(self.client, "incident-search"), [])
        self.assertEqual(self.desk.assess("CL-303").started[0], "incident-search")

    def test_nobody_starts_before_the_claim_is_judged(self):
        client = ScriptedClient([
            reply("tool_use", tool_use("t1", "start_subagent", {"subagent": "incident-search", "question": "Anything?"})),
            reply("end_turn", text("I could not go on."))])
        case = RiskDesk(client).assess("CL-303")
        self.assertEqual(case.started, [])
        self.assertIn("judge_claim", errors_seen(client)[0]["error"])
        self.assertEqual(store.outcome("CL-303"), "with a person (no risk report: end_turn)")

    def test_every_brief_holds_its_own_claim_only(self):
        for claim_id in QUEUE:
            self.desk.assess(claim_id)
        briefs = [b for name in TEAM for b in sent_to(self.client, name)]
        self.assertEqual((len(briefs), {len(claims_in(b)) for b in briefs}), (11, {1}))
        self.assertGreater(len(claims_in(json.dumps(self.desk.history, default=vars))), 1)  # the coordinator remembers more

    def test_a_question_about_another_claim_is_refused(self):
        with self.assertRaisesRegex(ValueError, "CL-303"):
            write_brief(Case({"claim_id": "CL-301"}), "synthesis", "Is this like CL-303?")

    def test_the_coordinators_reason_stays_out_of_the_brief(self):
        case = Case({"claim_id": "CL-301"}, "routine", "much smaller than CL-303")
        self.assertEqual(claims_in(write_brief(case, "synthesis", "How high is the risk?")), ["CL-301"])

    def test_the_old_desk_rates_a_claim_with_another_claims_incidents(self):
        history: list[str] = []
        for claim_id in ("CL-303", "CL-301"):
            old_desk.assess(self.client, claim_id, history)
        self.assertEqual(claims_in(sent_to(self.client, "synthesis")[-1]), ["CL-301", "CL-303"])
        self.assertIn("IN-44", " ".join(store.REPORTS["CL-301"]["reasons"]))
        store.reset()
        for claim_id in ("CL-303", "CL-301"):
            self.desk.assess(claim_id)
        self.assertNotIn("IN-", " ".join(store.REPORTS["CL-301"]["reasons"]))

    def test_a_timeout_comes_back_with_what_the_next_decision_needs(self):
        self.desk.assess("CL-305")
        error = errors_seen(self.client)[0]
        self.assertEqual((error["errorCategory"], error["isRetryable"], error["attempts"]), ("transient", True, 2))
        self.assertEqual((error["attempted_query"], error["partial_results"]), ("storm, Riverside", []))
        self.assertIn("policy alone", error["recovery_suggestion"])

    def test_a_small_claim_goes_on_without_the_search_and_the_report_says_so(self):
        self.desk.assess("CL-305")
        self.assertEqual(store.REPORTS["CL-305"]["made_from"], "policy only (incident-search failed)")
        self.assertEqual(store.HANDOVERS, [])
        self.assertIn("incident-search: FAILED", sent_to(self.client, "synthesis")[0])

    def test_a_large_claim_without_the_search_goes_to_a_person(self):
        self.desk.assess("CL-306")
        self.assertNotIn("CL-306", store.REPORTS)
        self.assertEqual([h["claim_id"] for h in store.HANDOVERS], ["CL-306"])

    def test_failed_not_started_and_nothing_found_all_look_different(self):
        claim = {"claim_id": "CL-301"}
        policy = {"policy-analysis": ["covered"]}
        cases = [Case(claim, "routine", "a burst pipe", policy),
                 Case(claim, "unusual", "storm", policy | {"incident-search": ["The archive has no such incident."]}),
                 Case(claim, "unusual", "storm", policy, {"incident-search": {"description": "no answer", "partial_results": []}})]
        self.assertEqual([made_from(c) for c in cases],
                         ["policy only (routine claim, no search)", "policy and incidents", "policy only (incident-search failed)"])
        self.assertEqual(len({write_brief(c, "synthesis", "How high is the risk?") for c in cases}), 3)

    def test_what_a_failed_subagent_did_find_is_kept(self):
        script = [reply("tool_use", tool_use("t1", "search_incidents", {"damage": "storm", "area": "Harbour"}),
                        tool_use("t2", "search_incidents", {"damage": "storm", "area": "Riverside"})),
                  reply("end_turn", text("One of two searches worked."))]
        result, _ = run_subagent(ScriptedClient(script), TEAM["incident-search"], "Claim CL-305", risk_tools.call_tool)
        error = read_result(result["content"])
        self.assertTrue(result["isError"])
        self.assertEqual([i["incident_id"] for i in error["partial_results"][0]["incidents"]], ["IN-41", "IN-44"])
        case = Case({"claim_id": "CL-305"}, "unusual", "storm", failures={"incident-search": error})
        self.assertIn("IN-44", write_brief(case, "synthesis", "How high is the risk?"))

    def test_a_second_try_that_works_is_no_failure(self):
        tries = []

        def archive(name, args):
            tries.append(name)
            return risk_tools.call_tool(name, args if len(tries) == 1 else args | {"area": "Harbour"})  # answers the second time

        again = reply("tool_use", tool_use("t", "search_incidents", {"damage": "storm", "area": "Riverside"}))
        client = ScriptedClient([again, again, reply("end_turn", text("IN-41 fits."))])
        result, used = run_subagent(client, TEAM["incident-search"], "Claim CL-305", archive)
        self.assertEqual((result["isError"], read_result(result["content"])["findings"], len(used)), (False, "IN-41 fits.", 2))

    def test_a_gap_starts_one_subagent_again_and_not_all(self):
        case = self.desk.assess("CL-303")
        self.assertEqual(case.started, ["incident-search", "policy-analysis", "synthesis", "policy-analysis", "synthesis"])
        self.assertEqual((store.REPORTS["CL-303"]["version"], store.REPORTS["CL-303"]["gaps"]), (2, []))

    def test_synthesis_that_files_nothing_has_failed(self):
        client = ScriptedClient([
            reply("tool_use", tool_use("t1", "judge_claim", {"kind": "routine", "reason": "a burst pipe"})),
            reply("tool_use", tool_use("t2", "start_subagent", {"subagent": "synthesis", "question": "How high is the risk?"})),
            reply("end_turn", text("I rated it low.")),  # synthesis: words, but no write_report
            reply("end_turn", text("The report is filed."))])  # the coordinator believes it
        RiskDesk(client).assess("CL-301")
        self.assertEqual(errors_seen(client)[0]["errorCategory"], "unfinished")
        self.assertEqual(store.outcome("CL-301"), "with a person (no risk report: end_turn)")

    def test_the_coordinator_can_only_delegate_and_subagents_only_do_their_job(self):
        own = {t["name"] for t in self.desk.tools}
        self.assertEqual(own, {"judge_claim", "start_subagent", "hand_to_person"})
        for who in TEAM.values():
            self.assertFalse(own & set(who.tools))
        self.assertEqual(TEAM["synthesis"].tools, ("write_report",))

    def test_a_search_that_could_not_run_never_looks_like_nothing_found(self):
        for damage, area in ((None, "Harbour"), ("", "Harbour"), ("hail", "Harbour"), ("storm", ["Harbour"]), ("storm", "Nowhere")):
            self.assertTrue(risk_tools.call_tool("search_incidents", {"damage": damage, "area": area})["isError"], (damage, area))
        nothing = risk_tools.call_tool("search_incidents", {"damage": "glass", "area": "Harbour"})
        self.assertEqual((nothing["isError"], read_result(nothing["content"])), (False, {"incidents": []}))

    def test_a_subagent_that_says_nothing_has_failed(self):
        result, _ = run_subagent(ScriptedClient([reply("end_turn")]), TEAM["incident-search"], "Claim CL-303", risk_tools.call_tool)
        self.assertEqual((result["isError"], read_result(result["content"])["errorCategory"]), (True, "unfinished"))

    def test_a_report_counts_when_synthesis_files_it_and_says_nothing(self):
        report = {"rating": "low", "reasons": ["Clause 3.1 covers a burst pipe."], "gaps": []}
        case = Case({"claim_id": "CL-301"}, "routine", "a burst pipe")
        desk = RiskDesk(ScriptedClient([reply("tool_use", tool_use("t1", "write_report", report)), reply("end_turn")]))
        result = desk.start(case, "synthesis", "How high is the risk?")
        self.assertEqual((result["isError"], case.failures), (False, {}))

    def test_bad_inputs_come_back_as_errors_and_file_nothing(self):
        case = Case({"claim_id": "CL-301"}, "routine", "a burst pipe")
        good = {"judge_claim": {"kind": "routine", "reason": "a burst pipe"}, "hand_to_person": {"reason": "no policy"},
                "start_subagent": {"subagent": "policy-analysis", "question": "Is it covered?"}}
        for name, args in good.items():
            for key in args:
                for bad in (None, " ", ["x"], 7):
                    self.assertTrue(self.desk.call_tool(case, name, args | {key: bad})["isError"], (name, key, bad))
        self.assertTrue(self.desk.call_tool(case, "judge_claim", {"kind": "strange", "reason": "?"})["isError"])
        for bad in ({"reasons": None}, {"reasons": []}, {"reasons": [" "]}, {"gaps": None}, {"gaps": "none"}, {"rating": None}):
            args = {"rating": "low", "reasons": ["covered"], "gaps": []} | bad
            self.assertTrue(self.desk.subagent_tool(case, "write_report", args)["isError"], bad)
        self.assertEqual((case.kind, store.HANDOVERS, store.REPORTS), ("routine", [], {}))

    def test_a_brief_gives_no_reason_that_nobody_knows(self):
        brief = write_brief(Case({"claim_id": "CL-303"}, "unusual", "storm"), "synthesis", "How high is the risk?")
        self.assertIn("incident-search: not started. The claim was judged unusual.", brief)
        self.assertNotIn("because", brief)


if __name__ == "__main__":
    unittest.main()
