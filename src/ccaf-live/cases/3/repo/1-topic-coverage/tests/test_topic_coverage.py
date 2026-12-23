"""C3.1: no subagent starts before the whole topic is mapped, and the report says what it covers."""

import copy
import json
import threading
import unittest

from backend import library
from claude_env import ScriptedClient, reply, text, tool_use
from coordinator import coverage
from coordinator.research import Research
from coordinator.topic_map import ANGLES, THINK, TopicMap, check_calls, read_map
from demo import scripted_claude as demo
from prompts import files
from subagents.runner import read_result
from subagents.tools import call_tool

TEAM = list(files.team())
WITHOUT_RULES = [row for row in demo.COMPLETE if row[0] != "rules"]


def read(split: list, accepted: TopicMap | None = None, **changes) -> tuple[TopicMap, list[str]]:
    return read_map(copy.deepcopy(demo.hand_in(split).input) | changes, TEAM, accepted or TopicMap())


def run(*coordinator: object) -> tuple[Research, str, ScriptedClient]:
    """The coordinator after the fix, with these replies for it. The subagents are the demo's."""
    replies = iter(coordinator)

    def claude(**request):
        return next(replies) if "Agent" in {t["name"] for t in request["tools"]} else demo.subagent(request["messages"])

    client = ScriptedClient([claude] * 60)
    research = Research(client, demo.TOPIC)
    return research, research.run(), client


def last_results(client: ScriptedClient) -> list[dict]:
    """The tool results in the coordinator's last request."""
    return [m for m in client.requests[-1]["messages"] if m["role"] == "user"][-1]["content"]


def hand_in(split: list):
    return reply("tool_use", demo.hand_in(split))


def map_of_one():
    """A map for a narrow topic: one domain, and a reason at every other angle."""
    block = demo.hand_in(demo.COMPLETE[:1])
    block.input["angles_without_a_domain"] = [{"reason": "only about claims", "angle": a} for a in ANGLES if a != "money"]
    return reply("tool_use", block)


def report(words: str = demo.REPORT_AFTER):
    return reply("end_turn", text(words))


class MapTest(unittest.TestCase):
    def test_the_narrow_split_is_not_accepted_as_a_map(self):
        _, problems = read(demo.NARROW)
        self.assertIn("no domain and no reason for: rules, emerging, industry", problems)
        self.assertIn("Blockchain hospital administration has subjects of another domain: billing, patient files", problems)
        self.assertEqual(read(demo.COMPLETE)[1], [])

    def test_more_subtasks_of_the_same_kind_do_not_help(self):
        many = [("money", f"Payments, part {n}", demo.ANY, [f"part {n}"], "") for n in range(1, 7)]  # six, all about money
        self.assertEqual(read(many)[1], ["no domain and no reason for: data, operations, rules, emerging, industry"])

    def test_an_angle_can_be_left_out_with_a_reason_that_the_reader_sees(self):
        reasons = [{"reason": "only about one fee", "angle": angle} for angle in ANGLES if angle != "money"]
        topic_map, problems = read(demo.COMPLETE[:1], angles_without_a_domain=reasons)
        self.assertEqual(problems, [])
        self.assertIn("Left out, rules: only about one fee", coverage.note(topic_map, {}, ""))
        blank = [{"reason": " ", "angle": "rules"}]
        self.assertIn("no domain and no reason for: rules", read(WITHOUT_RULES, angles_without_a_domain=blank)[1])

    def test_an_accepted_domain_cannot_be_dropped_later(self):
        accepted, _ = read(demo.COMPLETE)
        reasons = [{"reason": "no time", "angle": "rules"}]
        _, problems = read(WITHOUT_RULES, accepted, angles_without_a_domain=reasons)
        self.assertEqual(problems, ["domains of the accepted map are gone: Regulatory compliance"])
        one_more = ("data", "Research data", demo.ANY, ["study data"], "")
        self.assertEqual(read([*demo.COMPLETE, one_more], accepted)[1], [])  # adding a domain is fine
        small = [(angle, name.lower(), *rest) for angle, name, *rest in demo.COMPLETE]
        self.assertEqual(list(read(small, accepted)[0].domains), list(accepted.domains))  # it keeps its first name

    def test_a_broken_map_is_an_error_and_not_a_crash(self):
        wrong_types = {"domain": ["x"], "angle": ["money"], "scope": "all", "expected_subagent": None}
        for domains in (None, [], "payments", ["payments"], [{}], [wrong_types]):
            topic_map, problems = read_map({"identified_domains": domains}, TEAM, TopicMap())
            self.assertTrue(problems)
            self.assertEqual(topic_map.domains, {})
        self.assertTrue(read_map(None, TEAM, TopicMap())[1])
        none = [{"reason": "not needed", "angle": angle} for angle in ANGLES]
        self.assertEqual(read([], angles_without_a_domain=none)[1], ["the map has no domain"])  # a reason for everything


class StartTest(unittest.TestCase):
    def test_nobody_starts_without_a_map(self):
        research, _, client = run(reply("tool_use", *demo.start(demo.COMPLETE)), report("Done."))
        self.assertEqual(len(client.requests), 2)  # both from the coordinator
        self.assertTrue(all(r["is_error"] and THINK in r["content"] for r in last_results(client)))
        self.assertEqual(research.results, {})

    def test_a_forgotten_domain_holds_back_all_the_calls(self):
        research, words, client = run(hand_in(demo.COMPLETE), reply("tool_use", *demo.start(demo.COMPLETE[:3])), report())
        self.assertEqual(len(client.requests), 3)
        self.assertEqual(len(last_results(client)), 3)  # one result for each call, by its id
        missing = "Regulatory compliance, Telemedicine and genomic data, Clinical decision support"
        self.assertIn(f"no subagent for: {missing}", last_results(client)[0]["content"])
        self.assertIn("Coverage: 0 of 6 domains", words)
        self.assertEqual(research.results, {})

    def test_a_domain_gets_one_subagent_and_a_failed_one_can_start_again(self):
        topic_map, _ = read(demo.COMPLETE)
        calls, names = demo.start(demo.COMPLETE), set(topic_map.domains)
        twice = ["Payments and claims already has a subagent"]
        self.assertEqual(check_calls(calls + calls[:1], topic_map, TEAM, set(), set()), twice)  # two calls in one reply
        self.assertEqual(check_calls(calls[:1], topic_map, TEAM, {"Payments and claims"}, names), twice)  # it has findings
        self.assertEqual(check_calls(calls[:1], topic_map, TEAM, set(), names), [])  # it ended without findings
        other = tool_use("x", "Agent", {"subagent_type": demo.ANY, "domain": "Hospital food", "prompt": "Go."})
        self.assertEqual(check_calls([other], topic_map, TEAM, set(), names), ["Hospital food is not a domain of the map"])
        for broken in (None, {}, {"domain": "Medical records", "prompt": None, "subagent_type": demo.ANY}):
            self.assertEqual(len(check_calls([tool_use("x", "Agent", broken)], topic_map, TEAM, set(), names)), 1)

    def test_six_subagents_really_work_side_by_side(self):
        together = threading.Barrier(6, timeout=10)  # opens only when six subagents have started

        def claude(**request):
            if "Agent" not in {t["name"] for t in request["tools"]} and len(request["messages"]) == 1:
                together.wait()
            return demo.scripted_claude(**request)

        research = Research(ScriptedClient([claude] * 60), demo.TOPIC, side_by_side=True)
        self.assertIn("Coverage: 5 of 6 domains", research.run())


class CoverageTest(unittest.TestCase):
    def test_the_same_topic_before_and_after(self):
        before = Research(ScriptedClient(demo.SCRIPT), demo.TOPIC, mapped=False)
        before.run()
        self.assertTrue(all(result.findings for result in before.results.values()))  # every subagent did its job
        used = [label for label, count in coverage.by_label(before.report).items() if count]
        self.assertEqual(used, ["payments", "medical records"])
        after = Research(ScriptedClient(demo.SCRIPT), demo.TOPIC)
        words = after.run()
        self.assertTrue(all(coverage.by_label(after.report).values()))  # all five labels
        self.assertIn("Searched, nothing found: Telemedicine and genomic data", words)
        self.assertNotIn("Cited, but", words)

    def test_a_gap_never_looks_like_a_covered_domain(self):
        never_opened = '{"findings": [{"claim": "It works.", "source_id": "S-01"}]}'
        stopped = [("max_tokens", "", "max_tokens"),
                   ("end_turn", "", "no result in its last message"),
                   ("end_turn", '{"findings": []}', "it ended without a search"),
                   ("end_turn", never_opened, "it named only sources that it had not opened")]
        for stop_reason, words, why in stopped:
            client = ScriptedClient([map_of_one(), reply("tool_use", *demo.start(demo.COMPLETE[:1])),
                                     reply(stop_reason, text(words)), report("Claims are paid faster (S-01).")])
            research = Research(client, demo.TOPIC)
            note = research.run()
            self.assertEqual(research.results["Payments and claims"].stopped, why)
            self.assertIn("Coverage: 0 of 1 domains", note)
            self.assertIn("Cited, but no subagent found it: S-01", note)
            self.assertTrue(last_results(client)[0]["is_error"])

    def test_an_empty_or_cut_off_reply_is_not_a_report(self):
        cases = [("end_turn", "", "the reply was empty"), ("refusal", "", "refusal"), ("max_tokens", "Block", "max_tokens")]
        for stop_reason, last_words, why in cases:
            _, words, _ = run(reply(stop_reason, text(last_words)))
            self.assertIn(f"[no report: {why}]", words)
            self.assertIn("Coverage: unknown", words)

    def test_findings_that_the_report_leaves_out_are_named(self):
        _, words, _ = run(hand_in(demo.COMPLETE), reply("tool_use", *demo.start(demo.COMPLETE)), report(demo.REPORT_BEFORE))
        self.assertIn("Coverage: 2 of 6 domains", words)
        left_out = "Drug development; Regulatory compliance; Clinical decision support"
        self.assertIn(f"Researched, but the report doesn't use it: {left_out}", words)

    def test_only_an_opened_source_makes_a_finding(self):
        findings = [{"claim": "Paid faster.", "source_id": "S-01"}, {"claim": "Cheaper.", "source_id": "S-03"}]
        self.assertEqual(read_result(json.dumps({"findings": findings}), {"S-01"}, 1).sources, ["S-01"])


class FilesTest(unittest.TestCase):
    def test_the_agent_files_and_the_code_describe_one_team(self):
        coordinator = files.agent(files.COORDINATOR)
        self.assertEqual(coordinator.tools, (f"Agent({', '.join(sorted(TEAM, key=coordinator.tools[0].index))})",))
        self.assertEqual(len(TEAM), 6)
        self.assertTrue(all(who.tools == ("WebSearch", "WebFetch") for who in files.team().values()))
        for angle in ANGLES:
            self.assertIn("only this industry" if angle == "industry" else angle, coordinator.prompt)

    def test_no_comment_and_no_label_reaches_claude(self):
        client = ScriptedClient(demo.SCRIPT)
        Research(client, demo.TOPIC).run()
        sent = " ".join(str(request["system"]) + str(request["messages"][0]["content"]) for request in client.requests)
        for own in ("C3.1", "<!--", "{topic}", "{angles}"):
            self.assertNotIn(own, sent)
        self.assertNotIn("label", str(library.search("insurance claims")) + str(library.document("S-01")))

    def test_the_tools_answer_a_wrong_call_with_an_error(self):
        self.assertEqual(call_tool("search_web", {"query": "telemedicine genomic"}), ({"results": []}, False))  # an answer
        for name, args in (("search_web", {"query": None}), ("search_web", {"query": " "}), ("fetch_document", {}),
                           ("fetch_document", None), ("fetch_document", {"source_id": "S-99"}), ("open_file", {"path": "x"})):
            self.assertTrue(call_tool(name, args)[1])


if __name__ == "__main__":
    unittest.main()
