"""C3.2: a claim and its source travel together, from the subagent that read the source to the report."""

import copy
import json
import re
import unittest

from backend import library
from claude_env import ScriptedClient, reply, text
from coordinator.pipeline import TEAM, Brief, after, before
from demo import scripted_claude as demo
from prompts import files
from provenance import contract, report
from subagents.tools import call_tool

BRIEF = Brief(demo.TOPIC, demo.DOMAINS, demo.DOCUMENTS)
FORMAT = contract.finding_format(BRIEF.domains)
READ = {source["url"]: source for source in [*library.WEB, *library.DOCUMENTS, *library.STUDIES]}
FINDINGS = {f"F{n}": finding for n, finding in enumerate([demo.F1, demo.F2, demo.F3, demo.F4, demo.F5], 1)}
OTHERS_REPLY = [demo.READ, demo.as_json(findings=[demo.F3, demo.F4]), demo.STUDIES, demo.as_json(findings=[demo.F5])]
LAST_REPLY = demo.as_json(claims=demo.LAST_DRAFT, coverage_gaps=demo.GAPS)


def check(*findings: object) -> tuple[list, list]:
    return contract.check(json.dumps({"findings": findings}), READ, FORMAT)


def draft_of(*claims: object) -> report.Draft:
    return report.read_draft(json.dumps({"claims": claims, "coverage_gaps": []}), FINDINGS)


def run(replies: list):
    """The team after the fix, on these replies. Returns the outcome, the client and the log."""
    client, log = ScriptedClient(replies), []
    return after(client, BRIEF, log=log.append), client, log


def prompts_to(client: ScriptedClient, name: str) -> list[dict]:
    return [request for request in client.requests if request["system"] == files.agent(name).prompt]


class ContractTest(unittest.TestCase):
    def test_prose_is_not_a_hand_over(self):
        for words in ("Studies and vendors agree that blockchain speeds up enrollment a lot.", "", "null", "[]", "{}",
                      '"findings"', '{"findings": null}', '{"findings": "many"}', '{"findings": [{"claim": "cut o'):
            kept, problems = contract.check(words, READ, FORMAT)
            self.assertEqual(kept, [])
            self.assertEqual(len(problems), 1, words)
        self.assertEqual(contract.check('{"findings": []}', READ, FORMAT), ([], []))  # "I found nothing" is an answer

    def test_a_finding_without_its_source_does_not_fit_the_format(self):
        for name in FORMAT["required"]:
            without = {key: value for key, value in demo.F1.items() if key != name}
            self.assertEqual(check(without), ([], [f"finding 1: {name} is missing"]))
        wrong = {"claim": " ", "evidence_excerpt": "Yes.", "source_url": "", "source_document_name": None, "source_type": "blog",
                 "publication_date": "March 2024", "confidence_level": "very", "domain": "payments"}
        for name, value in wrong.items():
            kept, problems = check(demo.F1 | {name: value})
            self.assertEqual(kept, [])
            self.assertTrue(problems[0].startswith(f"finding 1: {name} doesn't fit"), problems)
        self.assertEqual(check(demo.F1 | {"note": "x"})[1], ["finding 1: note is not a field of the format"])
        self.assertEqual(check(None, "F1", [])[1], [f"finding {n}: not an object with fields" for n in (1, 2, 3)])

    def test_a_finding_says_only_what_its_source_says(self):
        self.assertEqual(check(*FINDINGS.values()), (list(FINDINGS.values()), []))
        wrong = [{"source_url": "https://example.com/never-read"}, {"source_url": demo.F5["source_url"]},
                 {"source_document_name": "Nature"}, {"publication_date": "2024-03-16"}, {"publication_date": None},
                 {"evidence_excerpt": "Enrollment delays dropped from 4 weeks to just 1 week."},
                 {"claim": "Blockchain consent cut enrollment delays by 75%"}]
        for change in wrong:
            self.assertEqual(check(demo.F1 | change)[0], [], change)

    def test_a_page_without_a_date_gets_no_invented_one(self):
        self.assertIsNone(demo.F2["publication_date"])
        self.assertEqual(check(demo.F2)[1], [])
        self.assertEqual(check(demo.F2 | {"publication_date": "2026-01-15"})[1],
                         ["finding 1: publication_date is not the source's: null"])

    def test_an_excerpt_cannot_leave_out_the_condition_of_its_sentence(self):
        half = demo.F5 | {"claim": "Inspectors accept a ledger", "evidence_excerpt": "Inspectors accept it if every entry"}
        for excerpt in ("Inspectors accept it", half["evidence_excerpt"], "accept it if every entry names its author.",
                        "Inspectors  accept it if every entry names its author", " " * 30):
            self.assertEqual(check(half | {"evidence_excerpt": excerpt})[0], [], excerpt)
        self.assertEqual(check(demo.F3 | {"evidence_excerpt": "Enrollment took the same time in both groups."})[1], [])


class HandOverTest(unittest.TestCase):
    def test_a_broken_finding_goes_back_to_its_subagent_and_not_on_to_synthesis(self):
        _, client, log = run(demo.AFTER)
        web = prompts_to(client, "web-search")
        self.assertEqual(len(web), 3)  # search, first hand-over, corrected hand-over
        returned = [m["content"] for m in web[-1]["messages"] if isinstance(m["content"], str)][1]
        self.assertIn("finding 2: source_url doesn't fit", returned)
        self.assertNotIn("just 1 week", str(prompts_to(client, "synthesis")[0]["messages"][0]))
        self.assertLess(log.index("[4] back to web-search: correct it and hand it over again"),
                        log.index("[5] synthesis gets 5 findings, with all fields"))

    def test_synthesis_gets_every_field_of_every_finding(self):
        outcome, client, _ = run(demo.AFTER)
        self.assertEqual(json.loads(outcome.passed_on), FINDINGS)
        self.assertIn(outcome.passed_on, prompts_to(client, "synthesis")[0]["messages"][0]["content"])
        self.assertNotIn("tools", prompts_to(client, "synthesis")[0])

    def test_a_finding_that_stays_broken_is_left_out_and_the_report_says_so(self):
        broken = demo.as_json(findings=[demo.F1, demo.F2 | {"source_url": ""}])
        lone = [demo.claim(demo.ENROLLMENT, ["F1"], ["F2"], "low"),
                demo.claim("Time stamps show late changes", ["F3"], [], "low"),
                demo.claim("Inspectors accept a ledger", ["F4"], [], "low")]
        outcome, client, _ = run([demo.SEARCH, broken, broken, broken, *OTHERS_REPLY,
                                  demo.as_json(claims=lone, coverage_gaps=[])])
        self.assertEqual(len(prompts_to(client, "web-search")), 4)
        self.assertEqual(outcome.count(), "4 of 5 sources passed on, 3 of 3 claims traced")
        self.assertTrue(outcome.notes[0].startswith("Left out, web-search: finding 2: source_url doesn't fit"))

    def test_a_finding_that_is_dropped_instead_of_corrected_is_noticed(self):
        first, second = demo.AFTER[1], demo.as_json(findings=[demo.F1])
        outcome, _, _ = run([demo.SEARCH, first, second, *OTHERS_REPLY, LAST_REPLY, LAST_REPLY, LAST_REPLY])
        self.assertIn("Read by web-search, but no finding from it: https://example.com/quillbrook", outcome.notes)

    def test_a_subagent_that_stops_early_leaves_a_gap_with_its_name(self):
        for reason in ("refusal", "max_tokens"):
            cut_off = reply(reason, text('{"findings": [{"claim": "Blockchain'))
            outcome, _, _ = run([cut_off, *OTHERS_REPLY, demo.as_json(claims=[], coverage_gaps=[])] + [LAST_REPLY] * 2)
            self.assertIn(f"web-search stopped early: {reason}", outcome.notes)
            self.assertIn("No finding from web-search", outcome.notes)
        nothing = demo.as_json(findings=[])
        outcome, client, _ = run([nothing] * 3)  # nobody found anything: synthesis has nothing to write from
        self.assertEqual((outcome.claims, len(client.requests)), ([], 3))
        self.assertEqual(outcome.notes[-1], "No report: there is no finding to write it from")

    def test_an_empty_reply_is_not_a_hand_over(self):
        outcome, client, _ = run([demo.SEARCH, reply("end_turn"), demo.AFTER[2], *OTHERS_REPLY, LAST_REPLY])
        self.assertEqual(outcome.count(), "5 of 5 sources passed on, 3 of 3 claims traced")
        self.assertTrue(all(message["content"] for request in client.requests for message in request["messages"]))

    def test_a_conversation_only_grows_at_its_end(self):
        seen = []

        def watched(item):
            def answer(**request):
                seen.append(copy.deepcopy(request))
                return item
            return answer

        run([watched(item) for item in demo.AFTER])
        for name in (*TEAM, "synthesis"):
            mine = [request for request in seen if request["system"] == files.agent(name).prompt]
            self.assertGreater(len(mine), 1)
            for earlier, later in zip(mine, mine[1:]):  # only the messages change, and only by what is added
                self.assertEqual(later["messages"][:len(earlier["messages"])], earlier["messages"])
                self.assertEqual({**later, "messages": 0}, {**earlier, "messages": 0})


class ReportTest(unittest.TestCase):
    def test_a_claim_needs_a_finding(self):
        draft = draft_of(*demo.FIRST_DRAFT)
        self.assertEqual(draft.refused, [demo.INVENTED])
        self.assertEqual(draft.problems[0], f'no finding behind "{demo.INVENTED}"')
        for behind, against in (([], ["F3"]), (["F9"], []), (["F1"], ["F1"]), (["F1", "F9"], [])):
            self.assertEqual(draft_of(demo.claim("It works", behind, against, "high")).claims, [], (behind, against))

    def test_a_number_that_no_finding_has_is_refused(self):
        draft = draft_of(demo.claim("Blockchain cuts enrollment time by 75%", ["F1", "F2"], ["F3"], "high"))
        self.assertIn("the number 75 is in no finding", draft.problems[0])

    def test_one_side_of_a_conflict_cannot_disappear(self):
        draft = draft_of(*demo.FIRST_DRAFT)
        self.assertEqual(draft.unplaced, ["F3"])
        self.assertIn("F3 is in no claim", draft.problems[-1])
        self.assertEqual(draft_of(*demo.LAST_DRAFT).problems, [])

    def test_a_draft_that_is_no_draft_loses_no_finding(self):
        for words in ("", "Blockchain is great.", "null", '{"claims": null}', '{"claims": [null, "x", {"claim": 3}]}'):
            draft = report.read_draft(words, FINDINGS)
            self.assertEqual((draft.claims, draft.unplaced), ([], list(FINDINGS)))
            shown = "\n".join(report.left_over(draft, FINDINGS))
            self.assertTrue(all(finding["source_url"] in shown for finding in FINDINGS.values()))

    def test_after_the_last_draft_only_claims_with_a_finding_are_in_the_report(self):
        first = demo.as_json(claims=demo.FIRST_DRAFT, coverage_gaps=[])
        outcome, _, _ = run([*demo.AFTER[:7], first, first, first])
        self.assertNotIn(demo.INVENTED, "\n".join(outcome.claims))
        self.assertIn(f"Taken out, not backed by the findings: {demo.INVENTED}", outcome.notes)
        self.assertTrue(any(note.startswith("In no claim: Based on a comparison") and demo.F3["source_url"] in note
                            for note in outcome.notes))

    def test_every_source_is_written_out_the_best_first_with_both_dates(self):
        block = report.write(draft_of(*demo.LAST_DRAFT), FINDINGS)[0]
        for finding in (demo.F1, demo.F2, demo.F3):
            for name in ("evidence_excerpt", "source_url", "source_document_name", "source_type"):
                self.assertIn(finding[name], block)
        self.assertLess(block.index("for: peer_reviewed"), block.index("for: other, no date"))
        self.assertIn("CONFLICT: for 2024-03-15, no date; against 2022-06-30", block)
        self.assertEqual(sorted(report.CREDIBILITY), sorted(FORMAT["properties"]["source_type"]["enum"]))

    def test_two_findings_from_one_source_count_as_one_source(self):
        twice = {"F1": demo.F1, "F2": demo.F1 | {"claim": "The pilot had no comparison group"}}
        draft = report.Draft(claims=[demo.claim("Enrollment got faster", ["F1", "F2", "F2"], [], "low")])
        self.assertIn("  1 peer_reviewed; confidence: low", report.write(draft, twice)[0])


class BeforeAndAfterTest(unittest.TestCase):
    def test_the_same_topic_before_and_after(self):
        old, (new, _, _) = before(ScriptedClient(demo.BEFORE), BRIEF), run(demo.AFTER)
        self.assertEqual(old.sources, new.sources)  # both teams read the same five sources
        self.assertEqual(old.count(), "0 of 5 sources passed on, 0 of 4 claims traced")
        self.assertEqual(new.count(), "5 of 5 sources passed on, 3 of 3 claims traced")

    def test_the_prompts_are_complete_and_hold_no_comment(self):
        _, client, _ = run(demo.AFTER)
        for name in (*TEAM, "synthesis"):
            request = prompts_to(client, name)[0]
            sent = request["system"] + request["messages"][0]["content"]
            self.assertIn(demo.TOPIC, sent)
            for own in ("C3.2", "<!--", "Step ", "\n## "):
                self.assertNotIn(own, sent)
            self.assertIsNone(re.search(r"\{\w+\}", sent))
        for name in TEAM:
            words = prompts_to(client, name)[0]["messages"][0]["content"]
            self.assertTrue(all(field in words for field in FORMAT["required"]), name)

    def test_claude_and_the_check_read_one_format(self):
        _, client, _ = run(demo.AFTER)
        for name in TEAM:
            schema = prompts_to(client, name)[0]["output_config"]["format"]["schema"]
            self.assertEqual(schema["properties"]["findings"]["items"], FORMAT)
        memory = (files.PROJECT / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertIn(f"\n@{contract.SCHEMA_FILE}\n", memory)

    def test_a_wrong_tool_call_is_an_error_and_not_an_empty_result(self):
        self.assertEqual(call_tool("search_web", {"query": "weather tomorrow"}), ([], ""))  # searched, nothing matched
        for name, args in (("search_web", {"query": None}), ("search_web", {"query": " "}), ("search_studies", {}),
                           ("read_document", None), ("read_document", {"name": "report.pdf"}), ("open_file", {"path": "x"})):
            found, error = call_tool(name, args)
            self.assertEqual(found, [])
            self.assertTrue(error, (name, args))


if __name__ == "__main__":
    unittest.main()
