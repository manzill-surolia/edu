"""D2.1: descriptions keep their promises, wrong input is refused, and a word in the prompt that pulls is found.

The picks are scripted (demo/desk_questions.py), so these tests hold the code: what is sent, run, checked and counted."""

import json
import unittest

from backend import documents, store
from claude_env import ScriptedClient, reply, text, tool_use
from demo.desk_questions import QUESTIONS, scripted_claude
from descriptions.check import LONGEST, PARTS, check_tools, pulls
from descriptions.contracts import TOOLS
from descriptions.document_desk import ask, with_old_name
from descriptions.lookups import HANDLERS, call_tool, read_result
from descriptions.old_tools import OLD_TOOLS, RENAMED, call_old_tool
from descriptions.prompts import PULLING, REPAIRED, SYSTEM


def rewritten(name: str, old: str, new: str) -> list[dict]:
    """The new tools with one text changed."""
    tool = next(t for t in TOOLS if t["name"] == name)
    assert old in tool["description"]
    return [t | {"description": t["description"].replace(old, new)} if t is tool else t for t in TOOLS]


def ask_all(tools: list[dict], run_tool, system: str = SYSTEM) -> list:
    client = ScriptedClient([scripted_claude] * 50)
    return [ask(client, item, tools=tools, run_tool=run_tool, system=system) for item in QUESTIONS]


class CheckTest(unittest.TestCase):
    def test_the_tools_in_use_pass_and_every_old_one_fails(self):
        self.assertEqual(check_tools(TOOLS, call_tool), [])
        self.assertEqual(len(check_tools(OLD_TOOLS, call_old_tool)), len(OLD_TOOLS))
        self.assertEqual({t["name"] for t in TOOLS}, set(HANDLERS))

    def test_each_missing_part_is_found(self):
        for part in PARTS:
            findings = check_tools(rewritten("query_document_index", f"{part}: ", "Note, "), call_tool)
            self.assertEqual(findings, [f"query_document_index: no {part}"])

    def test_a_name_that_no_tool_has_any_more_is_found(self):
        self.assertIn("load_document", check_tools(with_old_name(), call_tool)[0])
        itself = rewritten("query_document_index", "use retrieve_internal_document", "use query_document_index")
        self.assertIn("not another tool", check_tools(itself, call_tool)[0])

    def test_a_promise_that_the_code_does_not_keep_is_found(self):
        self.assertIn("deductible", check_tools(rewritten("extract_coverage_terms", "deductible (dollars), ", ""), call_tool)[0])
        self.assertIn("pages", check_tools(rewritten("analyze_document", "title, ", "title, pages, "), call_tool)[0])

    def test_an_example_that_does_not_work_is_found(self):
        self.assertIn("EXAMPLE fails", check_tools(rewritten("analyze_document", '"DOC-35"}', '"35"}'), call_tool)[0])
        self.assertIn("no JSON", check_tools(rewritten("analyze_document", '{"document_id": "DOC-35"}', "DOC-35"), call_tool)[0])

    def test_a_description_that_would_be_cut_is_found(self):
        long = rewritten("analyze_document", "PURPOSE: ", "PURPOSE: " + "very " * LONGEST)
        self.assertIn("characters", check_tools(long, call_tool)[0])


class PromptTest(unittest.TestCase):
    def test_the_prompt_in_use_pulls_nowhere(self):
        for prompt in (SYSTEM, REPAIRED):
            self.assertEqual(pulls(prompt, TOOLS), [])

    def test_the_word_is_found_in_other_forms_too(self):
        self.assertEqual(pulls(PULLING, TOOLS), [("analyze", "analyze_document")])
        for sentence in ("Start by ANALYZING it.", "Do a full analysis.", "Analyse it."):
            self.assertEqual([name for _, name in pulls(sentence, TOOLS)], ["analyze_document"], sentence)
        self.assertEqual(len(pulls("Retrieve it first.", TOOLS)), 2)  # two tools begin with that word

    def test_a_full_name_or_another_word_does_not_count(self):
        self.assertEqual(pulls("For an overview call analyze_document.", TOOLS), [])
        self.assertEqual(pulls("Take extra care with every question, it is very important.", TOOLS), [])


class LookupTest(unittest.TestCase):
    def setUp(self):
        store.reset()

    def test_wrong_input_is_refused_before_anything_is_read(self):
        for name, args in [("retrieve_external_url", {"url": "DOC-32"}), ("retrieve_external_url", {"url": "http://weather.example"}),
                           ("retrieve_internal_document", {"document_id": "https://status.ternair.example/TA214"}),
                           ("analyze_document", {"document_id": None}), ("analyze_document", {}), ("analyze_document", None),
                           ("analyze_document", {"document_id": ["DOC-31"]}), ("analyze_document", {"document_id": "TC-118"}),
                           ("extract_coverage_terms", {"policy_id": "LT-204", "cover": "luggage"}),
                           ("extract_coverage_terms", {"policy_id": "LT-204", "cover": "baggage", "trip": "Porto"}),
                           ("query_document_index", {"query": "  "}), ("query_document_index", {"query": "?!"}), ("fetch_url", {})]:
            result = call_tool(name, args)
            self.assertTrue(result["isError"], (name, args))
            self.assertTrue(read_result(result)["error"])
        self.assertEqual(store.READS, [])

    def test_an_unknown_number_is_an_error_and_an_empty_search_is_not(self):
        self.assertTrue(call_tool("analyze_document", {"document_id": "DOC-99"})["isError"])
        self.assertTrue(call_tool("verify_claim_against_policy", {"claim_id": "TC-999"})["isError"])
        self.assertTrue(call_tool("extract_coverage_terms", {"policy_id": "LT-207", "cover": "delay"})["isError"])
        nothing = call_tool("query_document_index", {"query": "hail"})
        self.assertEqual((nothing["isError"], read_result(nothing)["total"]), (False, 0))

    def test_every_figure_can_be_found_in_the_policy(self):
        for policy_id in store.POLICIES:
            text = documents.DOCUMENTS[policy_id]["text"]
            covers = documents.policy_terms(policy_id)["covers"]
            self.assertEqual(len(covers), text.count("Section "))
            for terms in covers.values():
                self.assertIn(terms["source_quote"], text)
                self.assertIn(f"${terms['limit']:,} per trip. Deductible ${terms['deductible']}.", terms["source_quote"])

    def test_a_claim_is_checked_against_its_policy(self):
        found = {c: read_result(call_tool("verify_claim_against_policy", {"claim_id": c})) for c in store.CLAIMS}
        self.assertEqual({c: (r["is_covered"], r["payable"]) for c, r in found.items()},
                         {"TC-118": (True, 565), "TC-121": (False, 0), "TC-125": (True, 770), "TC-127": (True, 90), "TC-129": (False, 0)})
        self.assertIn("unattended", found["TC-121"]["reason"])
        self.assertIn("2026-08-01", found["TC-129"]["reason"])  # the claim is older than the policy


class DocumentDeskTest(unittest.TestCase):
    def test_every_tool_has_a_question_and_no_question_is_in_the_texts(self):
        self.assertEqual({q["tool"] for q in QUESTIONS}, set(HANDLERS))
        for item in QUESTIONS:  # or the comparison would only test copying
            self.assertNotIn(item["ask"], json.dumps(TOOLS) + SYSTEM + PULLING + REPAIRED)

    def test_the_old_texts_send_four_questions_to_the_wrong_tool(self):
        old = ask_all(OLD_TOOLS, call_old_tool)
        self.assertEqual([o.right for o in old], [False, True, True, False, False, False])
        self.assertEqual([o.answered for o in old], [o.right for o in old])
        self.assertFalse(old[0].run.calls[0].result["isError"])  # a tidy result, without the limit in it

    def test_the_new_texts_send_every_question_to_its_tool(self):
        client = ScriptedClient([scripted_claude] * 2)
        ask(client, QUESTIONS[0], tools=TOOLS, run_tool=call_tool)
        self.assertEqual(client.requests[0]["tools"], TOOLS)  # the descriptions really went out
        self.assertTrue(all(o.right and o.answered for o in ask_all(TOOLS, call_tool)))

    def test_one_word_in_the_prompt_spoils_good_descriptions(self):
        self.assertEqual([o.first for o in ask_all(TOOLS, call_tool, f"{SYSTEM}\n{PULLING}") if not o.right], ["analyze_document"] * 3)
        self.assertTrue(all(o.right for o in ask_all(TOOLS, call_tool, f"{SYSTEM}\n{REPAIRED}")))

    def test_the_first_call_counts_and_an_error_answers_nothing(self):
        detour = ScriptedClient([reply("tool_use", tool_use("a", "analyze_document", {"document_id": "DOC-32"})),
                                 reply("tool_use", tool_use("b", "retrieve_internal_document", {"document_id": "DOC-32"})),
                                 reply("end_turn", text("Their reference is TA-7731."))])
        done = ask(detour, QUESTIONS[4], tools=TOOLS, run_tool=call_tool)
        self.assertEqual((done.right, done.answered), (False, True))  # it got there, with one call too many
        for blocks in ([], [tool_use("a", "retrieve_internal_document", {"document_id": "TA-7731"})]):
            client = ScriptedClient([reply("tool_use" if blocks else "end_turn", *blocks), reply("end_turn", text("TA-7731"))])
            self.assertFalse(ask(client, QUESTIONS[4], tools=TOOLS, run_tool=call_tool).answered)  # the words are not proof

    def test_the_old_names_lead_to_the_new_ones(self):
        names = [RENAMED.get(t["name"], t["name"]) for t in OLD_TOOLS]
        self.assertEqual(sorted(names), sorted(HANDLERS))


if __name__ == "__main__":
    unittest.main()
