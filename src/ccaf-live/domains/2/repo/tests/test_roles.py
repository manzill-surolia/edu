"""Each agent has only the tools of its job, the first call is asked for and checked, and the gate opens on results.

Claude's part is scripted (demo/event_report.py), so these tests hold the code: the lists, the refusals and the report."""

import unittest

from agent.loop import Run, run_agent
from backend import documents, payouts, store
from claude_env import ScriptedClient, reply, text, tool_use
from demo.event_report import CLAIMS, EARLIER, FORM, STATUS, scripted_claude
from descriptions.check import check_tools, pulls
from descriptions.lookups import read_result
from roles.event_desk import MOST_QUESTIONS, EventDesk, form_request, writer_request
from roles.first_call import FORCING_MODEL, allows, must_call_a_tool, run_first
from roles.gate import LOOK_UPS
from roles.old_team import ALL_TOOLS, NAMES, old_call_tool
from roles.team import TEAM, tools_for

EVENT = {"flight": "TA214", "date": "2026-11-12", "place": "Porto", "cause": "strike"}


class Fresh(unittest.TestCase):
    def setUp(self):
        store.reset()
        self.desk = EventDesk(ScriptedClient([scripted_claude] * 60), FORM, CLAIMS)

    def use(self, who: str, name: str, **args) -> tuple[bool, dict]:
        """One tool call of one agent: did it work, and what came back."""
        result = self.desk.call_tool(TEAM[who], name, args)
        return not result["isError"], read_result(result)

    def ready(self) -> None:
        """The state in which the writer starts: the event is known, the flight's page and both claims are looked up."""
        self.use("researcher", "record_event", **EVENT)
        self.use("researcher", "retrieve_external_url", url=STATUS)
        for claim_id in CLAIMS:
            self.use("claims checker", "verify_claim_against_policy", claim_id=claim_id)


class ListTest(Fresh):
    def test_only_the_tools_of_the_job_are_sent(self):
        self.desk.write()
        sent = {request["system"]: {tool["name"] for tool in request["tools"]} for request in self.desk.client.requests}
        self.assertEqual(sent, {role.job: set(role.tools) for role in TEAM.values()})
        self.assertTrue(all(len(role.tools) <= 5 for role in TEAM.values()))

    def test_a_call_outside_the_list_is_refused_and_opens_nothing(self):
        self.ready()
        before = list(store.READS)
        for name, args in (("retrieve_external_url", {"url": STATUS}), ("retrieve_internal_document", {"document_id": "LT-204"}),
                           ("send_payout", {"claim_id": "TC-118", "amount": 1})):
            self.assertFalse(self.use("writer", name, **args)[0])
        self.assertFalse(self.use("researcher", "file_report", text="Done.")[0])
        self.assertEqual((store.READS, store.REPORTS), (before, []))

    def test_no_text_sends_to_a_tool_that_the_agent_does_not_have(self):
        for role in TEAM.values():
            self.desk.work.sources.update({"TC-127": "$90 can be paid.", "DOC-35": "A strike."})
            if role.name == "writer":
                self.use("researcher", "record_event", **EVENT)
            self.assertEqual(check_tools(tools_for(role), lambda name, args: self.desk.call_tool(role, name, args)), [], role.name)
            self.assertEqual(pulls(role.job, tools_for(role)), [], role.name)

    def test_the_old_list_had_every_tool_and_no_check(self):
        self.assertEqual([tool["name"] for tool in ALL_TOOLS], NAMES)
        self.assertEqual(len(NAMES), 10)
        self.assertFalse(old_call_tool("file_report", {"text": "TC-118: we pay $9,999."})["isError"])
        self.assertTrue(old_call_tool("send_payout", {"claim_id": "TC-118", "amount": 1})["isError"])
        self.assertEqual(payouts.PAYOUTS, [])


class FirstCallTest(Fresh):
    def test_what_each_choice_allows(self):
        named = {"type": "tool", "name": "record_event"}
        for blocks, expected in (([text("Which flight?")], [True, False, False, True]), ([tool_use("a", "other", {})], [True, True, False, False]),
                                 ([text("Now."), tool_use("a", "record_event", {})], [True, True, True, False])):
            answer = reply("end_turn", *blocks)
            self.assertEqual([allows(c, answer) for c in ({"type": "auto"}, {"type": "any"}, named, {"type": "none"})], expected)

    def first(self, *replies) -> tuple[Run, list[dict]]:
        client, role = ScriptedClient(list(replies)), TEAM["researcher"]
        run = run_first(client, "A form has come in.", "record_event", log=lambda _: None, system=role.job, tools=tools_for(role),
                        call_tool=lambda name, args: self.desk.call_tool(role, name, args))
        return run, client.requests

    def test_a_reply_without_the_call_is_asked_again_in_the_same_conversation(self):
        run, requests = self.first(reply("end_turn", text("Shall I?")), reply("tool_use", tool_use("a", "record_event", EVENT)),
                                   reply("end_turn", text("Done.")))
        self.assertEqual((run.answer, [c.name for c in run.calls]), ("Done.", ["record_event"]))
        self.assertEqual(requests[0]["tool_choice"], {"type": "auto"})  # the default model answers a forced choice with a 400
        self.assertEqual(requests[1]["messages"][:2], requests[2]["messages"][:2])
        self.assertTrue(all((r["system"], r["tools"]) == (requests[0]["system"], requests[0]["tools"]) for r in requests))

    def test_any_is_sent_with_thinking_off_and_the_reply_is_a_call(self):
        role, client = TEAM["researcher"], ScriptedClient([scripted_claude] * 3)
        for model, sent_to in (("claude-opus-5-6", FORCING_MODEL), ("claude-opus-5", "claude-opus-5"),
                               ("claude-fable-5", FORCING_MODEL)):
            used, answer = must_call_a_tool(client, form_request(FORM, documents.document(FORM)["text"]), system=role.job,
                                            tools=tools_for(role), model=model)
            self.assertEqual(used, sent_to)  # Opus 5.6 refuses "any"; Fable 5 takes it, but not thinking "disabled"
            self.assertEqual([block.type for block in answer.content], ["tool_use"])  # no text before the call
            self.assertTrue(allows({"type": "any"}, answer))
        for request in client.requests:
            self.assertEqual((request["tool_choice"], request["thinking"]), ({"type": "any"}, {"type": "disabled"}))

    def test_a_model_that_refuses_any_gives_its_reason(self):
        class Refused(Exception):
            status_code = 400

        def refuse(**request):
            raise Refused("tool_choice any is not supported by this model")
        role = TEAM["researcher"]
        used, answer = must_call_a_tool(ScriptedClient([refuse]), "A form.", system=role.job, tools=tools_for(role), model="claude-x")
        self.assertEqual((used, answer), (FORCING_MODEL, "tool_choice any is not supported by this model"))  # an unknown model

    def test_a_call_that_failed_is_not_the_first_call(self):
        wrong = tool_use("a", "record_event", EVENT | {"flight": "TA999"})
        run, requests = self.first(reply("tool_use", wrong), reply("end_turn", text("Done.")), reply("end_turn", text("Really.")))
        self.assertEqual((len(requests), self.desk.work.event), (3, {}))

    def test_a_reply_that_was_cut_off_is_not_asked_again(self):
        self.assertEqual(len(self.first(reply("max_tokens", text("The fli")))[1]), 1)

    def test_the_facts_must_stand_in_the_form_and_stay(self):
        for wrong in ({"flight": "TA999"}, {"date": "2026-11-13"}, {"place": "Lisbon"}, {"cause": "weather"}, {"flight": None}, {"date": ""}):
            self.assertFalse(self.use("researcher", "record_event", **EVENT | wrong)[0], wrong)
        worked, event = self.use("researcher", "record_event", **EVENT)
        self.assertEqual((worked, len(event["pages"])), (True, 2))
        self.assertTrue(self.use("researcher", "record_event", **EVENT)[0])
        self.assertFalse(self.use("researcher", "record_event", **EVENT | {"cause": "other"})[0])
        self.assertEqual(self.desk.work.event["cause"], "strike")


class GateTest(Fresh):
    def test_nothing_is_looked_up_before_the_event_is_recorded(self):
        args = dict(zip(LOOK_UPS, ({"url": STATUS}, {"document_id": "DOC-35"}, {"query": "strike"})))
        before = list(store.READS)
        for name in LOOK_UPS:
            worked, data = self.use("researcher", name, **args[name])
            self.assertFalse(worked)
            self.assertIn("record_event", data["error"])  # the error names the call to make first
        self.assertEqual(store.READS, before)
        self.use("researcher", "record_event", **EVENT)
        self.assertTrue(all(self.use("researcher", name, **args[name])[0] for name in LOOK_UPS))

    def test_a_report_waits_for_the_result_of_the_check_not_for_the_call(self):
        self.ready()
        report = f"TA214 left 7 hours 30 minutes late. [{STATUS}]"
        self.assertFalse(self.use("writer", "verify_fact", source=STATUS, words="7 hours 30 minutes")[1]["is_verified"])
        self.assertFalse(self.use("writer", "file_report", text=report)[0])
        self.assertTrue(self.use("writer", "verify_fact", source=STATUS, words="7 hours 10 minutes")[1]["is_verified"])
        self.assertFalse(self.use("writer", "file_report", text=report)[0])
        self.assertTrue(self.use("writer", "file_report", text=report.replace("30", "10"))[0])

    def test_a_figure_counts_only_for_the_source_it_was_found_in(self):
        self.ready()
        for claim_id, amount in (("TC-118", "$565"), ("TC-127", "$90")):
            self.use("writer", "verify_fact", source=claim_id, words=amount)
        for text_ in ("We pay $90. [TC-118]", "We pay $565.", "We pay $90. [TC-118] We pay $565. [TC-127]", "We pay $900. [TC-127]",
                      "Together we pay $655. [TC-118, TC-127]", "TC-118: we pay $90. [TC-127]", "It was on 12 November. [TC-127]"):
            self.assertFalse(self.use("writer", "file_report", text=text_)[0], text_)
        self.assertEqual(store.REPORTS, [])
        good = "On 2026-11-12: TA214.\nWe pay $565.00 [TC-118], and $90 [TC-127, DOC-34]"
        self.assertEqual(self.use("writer", "file_report", text=good), (True, {"report_id": "R-1", "lines": 2}))
        self.assertFalse(self.use("writer", "file_report", text=good)[0])  # once is enough

    def test_half_a_figure_or_a_bare_number_proves_nothing(self):
        self.ready()
        for source, words in ((STATUS, "10 minutes"), (STATUS, "7 hours"), ("TC-118", "$56"), ("TC-118", "$2,000"), ("TC-118", "65")):
            worked, data = self.use("writer", "verify_fact", source=source, words=words)
            self.assertFalse(worked and data["is_verified"], words)
        for args in ({"source": STATUS, "words": "7"}, {"source": "LT-204", "words": "$2,000"}, {"source": None, "words": "$90"},
                     {"source": "TC-127"}, {"source": "TC-127", "words": " "}):
            self.assertFalse(self.use("writer", "verify_fact", **args)[0], args)
        self.assertEqual(self.desk.work.verified, set())


class EventDeskTest(Fresh):
    def test_the_team_files_a_report_with_the_right_figures(self):
        self.assertEqual(self.desk.write(), "R-1")
        report = store.REPORTS[0]["text"]
        for right in ("7 hours 10 minutes", "$565", "$90"):
            self.assertIn(right, report)
        self.assertEqual([name for name, _ in self.desk.runs], ["researcher", "claims checker", "writer", "researcher"])

    def test_the_old_writer_reports_what_no_colleague_had_found(self):
        run_agent(ScriptedClient([scripted_claude] * 9), writer_request(EARLIER["event"], CLAIMS, EARLIER["findings"]),
                  system=TEAM["writer"].job, tools=ALL_TOOLS, call_tool=old_call_tool)
        self.assertIn("$2,000", store.REPORTS[0]["text"])
        self.assertEqual(store.READS[1:], [*EARLIER["event"]["pages"], "LT-204", "LT-211"])  # after setUp opened the form

    def test_an_answer_without_a_source_does_not_reach_the_report(self):
        self.ready()
        self.desk.client = ScriptedClient([reply("end_turn", text("I think it was sunny."))] * 9)
        for _ in range(MOST_QUESTIONS + 1):
            self.assertFalse(self.use("writer", "ask_coordinator", question="How was the weather?")[0])
        self.assertEqual(len(self.desk.client.requests), MOST_QUESTIONS)

    def test_a_report_that_does_not_come_goes_to_a_person(self):
        for replies in ([reply("end_turn", text("Which flight?"))] * 2, [reply("refusal")]):
            store.reset()
            self.assertEqual(EventDesk(ScriptedClient(list(replies)), FORM, CLAIMS).write(), "")
            self.assertEqual((store.REPORTS, payouts.TICKETS[0]["team"]), ([], "claims team"))


if __name__ == "__main__":
    unittest.main()
