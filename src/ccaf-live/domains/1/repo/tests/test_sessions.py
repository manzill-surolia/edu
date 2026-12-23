"""D1.7: code looks at what was replaced, then a session is resumed, started fresh or forked, and old texts never decide."""

import json
import unittest

from backend import claim_folder, store
from claude_env import ScriptedClient, reply, text, tool_use
from demo.claim_days import QUESTION, SCRIPT, scripted_claude
from sessions import old_desk
from sessions.long_claim import NAME, LongClaim, Unfinished
from sessions.saved_sessions import SavedSessions, Session
from sessions.sdk_sessions import sdk_options
from sessions.way_on import FORK, FRESH, NAME_CHANGES, RESUME, replaced_since, way_on
from tools.claim_tools import read_result

FRESH_NAME = f"{NAME}-fresh"


def finding(about: str, *documents: str, says: str = "?") -> dict:
    return {"about": about, "says": says, "documents": [*documents]}


def known(*replaced: str, total: int) -> Session:
    """A session with `total` findings. Each of the first ones rests on one of the documents in `replaced`."""
    names = [*replaced, *["POLICY"] * (total - len(replaced))]
    return Session("s", versions={name: 1 for name in claim_folder.NAMES},
                   findings={str(n): {"says": "?", "documents": [name]} for n, name in enumerate(names)})


class Recorder(ScriptedClient):
    """Keeps every request as it was at that moment. The loop goes on writing into the list it sends."""

    def _create(self, **request):
        response = super()._create(**request)
        self.requests[-1] = json.loads(json.dumps(request, default=vars))
        return response


class SessionsTest(unittest.TestCase):
    def setUp(self):
        store.reset()
        self.client = Recorder(SCRIPT)
        self.desk = LongClaim(self.client)

    def sent(self, since: int = 0) -> str:
        """Everything Claude was sent from this request on, as one text."""
        return json.dumps([r["messages"] for r in self.client.requests[since:]])

    def until(self, day: str) -> Session:
        """The investigation, up to date on the morning of this day."""
        session = self.desk.start()
        for morning in claim_folder.NEWS:
            claim_folder.new_day(morning)
            session = self.desk.up_to_date(session.name)
            if morning == day:
                break
        return session

    def refused(self, session: Session, name: str, args: dict) -> str:
        result = self.desk.run_tool(session, name, args)
        self.assertTrue(result["isError"], f"{name} {args} ran")
        return read_result(result["content"])["error"]

    # the choice
    def test_the_share_that_was_replaced_decides(self):
        claim_folder.new_day("Thursday")  # the statement
        for rest_on_it, total, want in ((0, 4, NAME_CHANGES), (1, 4, NAME_CHANGES), (2, 4, FRESH), (4, 4, FRESH), (0, 0, FRESH)):
            self.assertEqual(way_on(known(*["STATEMENT"] * rest_on_it, total=total)).way, want, (rest_on_it, total))

    def test_with_nothing_replaced_the_question_decides(self):
        session = known(total=4)
        self.assertEqual((way_on(session).way, way_on(session, compare=True).way), (RESUME, FORK))
        claim_folder.new_day("Thursday")  # a fork would copy the old text, so bringing it up to date comes first
        self.assertEqual(way_on(session, compare=True).way, NAME_CHANGES)

    # resume
    def test_a_resumed_session_has_the_whole_conversation_and_reads_nothing_again(self):
        self.desk.start()
        before = len(self.client.requests)
        self.assertIn("4,000 school calendars", self.desk.ask(NAME, QUESTION))  # no finding is about the orders
        self.assertEqual((len(self.client.requests) - before, self.desk.read), (1, []))
        self.assertEqual(len(self.client.requests[-1]["messages"]), 7)

    def test_what_was_sent_before_is_sent_again_unchanged(self):
        self.until("Thursday")
        requests = self.client.requests
        self.assertEqual(len({(r["system"], json.dumps(r["tools"])) for r in requests}), 1)
        for one, two in zip(requests, requests[1:]):
            if one["messages"][0] == two["messages"][0]:  # the same conversation, not the fresh one
                self.assertEqual(two["messages"][:len(one["messages"])], one["messages"])

    def test_the_saved_text_survives_a_round_trip(self):
        session = self.desk.start()
        again = SavedSessions()
        again.texts = json.loads(json.dumps(self.desk.saved.texts))  # as if it came out of a file on the next day
        loaded = again.load(NAME)
        self.assertEqual((loaded.versions, loaded.findings, len(loaded.messages)), (session.versions, session.findings, 6))
        self.assertEqual(loaded.messages[1]["content"][0]["name"], "read_document")
        self.assertRaises(LookupError, again.load, "cl-999")

    # start fresh
    def test_a_fresh_session_has_the_new_texts_and_none_of_the_old_ones(self):
        self.desk.start()
        since = len(self.client.requests)
        claim_folder.new_day("Wednesday")
        session = self.desk.up_to_date(NAME)
        sent = self.sent(since)
        for old in ("4,200", "after 10 days", "rollers are dry", "takes 25 days"):
            self.assertNotIn(old, sent)
        for new in ("9,800", "after 30 days", "rollers have rusted", "takes 5 days", "age: 4 years [STATEMENT]"):
            self.assertIn(new, sent)
        self.assertEqual((session.name, self.desk.read), (FRESH_NAME, ["POLICY"]))
        self.assertEqual(session.findings["repair"]["says"], "$9,800.00, 30 days")
        self.assertIn("4,200", self.desk.saved.texts[NAME])  # Monday's session is still there, as it was

    def test_a_finding_from_the_summary_still_depends_on_its_document(self):
        session = self.until("Wednesday")
        self.assertNotIn("2022", self.desk.saved.texts[session.name])  # this session has never seen the statement itself
        claim_folder.new_day("Thursday")
        self.assertEqual(way_on(session).shaky, ["age", "value"])

    # resume, and name what was replaced
    def test_only_the_named_document_is_read_again(self):
        session = self.until("Thursday")
        self.assertEqual((session.name, self.desk.read), (FRESH_NAME, ["STATEMENT"]))
        self.assertEqual((session.findings["age"]["says"], session.findings["value"]["says"]), ("3 years", "$14,000.00"))
        self.assertEqual(replaced_since(session), [])

    def test_reading_a_new_version_takes_back_what_the_old_one_showed(self):
        session = Session("s", versions={"QUOTE": 1, "OFFER": 1}, findings={
            "repair": {"says": "$4,200.00", "documents": ["QUOTE"]}, "new press": {"says": "$20,000.00", "documents": ["OFFER"]}})
        session.has_read("QUOTE", 1)
        self.assertEqual(len(session.findings), 2)  # the same version again changes nothing
        session.has_read("QUOTE", 2)
        self.assertEqual(list(session.findings), ["new press"])

    def test_claudes_word_that_it_has_read_again_does_not_count(self):
        self.until("Wednesday")
        claim_folder.new_day("Thursday")
        self.desk.client = ScriptedClient([reply("end_turn", text("I have read the new statement."))] * 2)
        with self.assertRaisesRegex(Unfinished, "STATEMENT not read again"):
            self.desk.up_to_date(FRESH_NAME)
        with self.assertRaises(Unfinished):
            self.desk.compare(FRESH_NAME)
        self.assertEqual(store.PROPOSALS, [])

    # fork
    def test_two_forks_share_the_start_and_never_see_each_other(self):
        base = self.until("Thursday")
        since = len(self.client.requests)
        filed = self.desk.compare(base.name)
        self.assertEqual([(p["way"], p["total"]) for p in filed], [("repair", 12800.00), ("replace", 14500.00)])
        repair, replace = (self.desk.saved.load(f"{base.name}-{way}") for way in ("repair", "replace"))
        size = len(base.messages)
        self.assertEqual(repair.messages[:size], replace.messages[:size])
        self.assertNotIn("one settlement: repair", json.dumps(replace.messages))
        self.assertNotIn("one settlement: replace", json.dumps(repair.messages))
        self.assertEqual({r["messages"][0]["content"] for r in self.client.requests[since:]}, {base.messages[0]["content"]})
        self.assertEqual((repair.parent, len(self.desk.saved.load(base.name).messages)), (base.name, size))

    def test_a_new_session_never_replaces_an_older_one(self):
        base = self.until("Thursday").name
        self.desk.compare(base)
        texts = dict(self.desk.saved.texts)
        self.desk.compare(base)  # once more
        self.desk.up_to_date(NAME)  # Monday's session, picked up a second time: fresh again
        self.assertEqual(self.desk.start().name, f"{NAME}-2")
        self.assertEqual({name: self.desk.saved.texts[name] for name in texts}, texts)
        self.assertLessEqual({f"{base}-repair-2", f"{FRESH_NAME}-2"}, set(self.desk.saved.texts))

    # what may not get through
    def test_a_settlement_from_an_old_text_is_refused_also_in_a_fork(self):
        base = self.until("Wednesday")
        branch = self.desk.saved.fork(base.name, "late")
        claim_folder.new_day("Thursday")  # replaced after the copy was made
        args = {"way": "repair", "machine": 9800, "days": 30}
        self.assertIn("STATEMENT", self.refused(branch, "propose_settlement", args))
        self.desk.run_tool(branch, "read_document", {"document": "STATEMENT"})
        self.assertFalse(self.desk.run_tool(branch, "propose_settlement", args)["isError"])
        self.assertEqual(len(store.PROPOSALS), 1)

    def test_a_run_that_breaks_off_leaves_the_saved_session_alone(self):
        self.desk.start()
        saved = dict(self.desk.saved.texts)
        for broken in (reply("max_tokens", text("4,000 sch")), reply("refusal")):
            self.desk.client = ScriptedClient([broken])
            self.assertRaises(Unfinished, self.desk.ask, NAME, QUESTION)
        claim_folder.new_day("Wednesday")
        self.desk.client = ScriptedClient([scripted_claude, reply("max_tokens")])
        self.assertRaises(Unfinished, self.desk.up_to_date, NAME)
        self.assertEqual(self.desk.saved.texts, saved)  # no half-finished fresh session either
        self.assertEqual(way_on(self.desk.saved.load(NAME)).way, FRESH)

    def test_an_empty_answer_is_not_passed_on(self):
        self.desk.start()
        self.desk.client = ScriptedClient([reply("end_turn")])
        self.assertRaises(Unfinished, self.desk.ask, NAME, QUESTION)

    def test_a_fork_without_a_settlement_is_unfinished(self):
        base = self.until("Thursday").name
        other_way = reply("tool_use", tool_use("t1", "propose_settlement", {"way": "replace", "machine": 14000, "days": 5}))
        self.desk.client = ScriptedClient([other_way, reply("end_turn", text("Done."))])  # asked for the repair
        with self.assertRaisesRegex(Unfinished, "no settlement for repair"):
            self.desk.compare(base)

    def test_a_finding_needs_a_subject_a_text_and_documents_that_were_read(self):
        session = Session("s", versions={"POLICY": 1})
        good = finding("standstill", "POLICY", says="$100.00 a day")
        for bad in (finding("repair", "QUOTE"), finding("weather", "POLICY"), finding("age"), finding("age", "POLICY", says=" "),
                    finding("age", "POLICY") | {"says": None}, finding("age", "POLICY") | {"documents": None},
                    finding("age", "POLICY") | {"documents": "POLICY"}, finding("age", "POLICY") | {"documents": [None]},
                    finding("age", "POLICY") | {"about": ["age"]}, {"about": "age"}, None):
            self.assertIn("Nothing was saved", self.refused(session, "save_findings", {"findings": [good, bad]}))
        for args in ({}, {"findings": None}):
            self.refused(session, "save_findings", args)
        self.assertEqual(session.findings, {})
        self.assertFalse(self.desk.run_tool(session, "save_findings", {"findings": [good]})["isError"])

    def test_inputs_that_are_missing_or_wrong_come_back_as_errors(self):
        session = Session("s")
        settlement = {"way": "repair", "machine": 9800, "days": 30}
        for name, args in (("read_document", {}), ("read_document", {"document": None}), ("read_document", {"document": ["QUOTE"]}),
                           ("read_document", {"document": "DIARY"}), ("propose_settlement", {}), ("read_mind", {}),
                           *(("propose_settlement", settlement | wrong) for wrong in (
                               {"way": "sell"}, {"way": None}, {"machine": None}, {"machine": 0}, {"machine": float("nan")}, {"machine": "much"},
                               {"days": -1}, {"days": None}, {"days": float("inf")}, {"machine": 19000}))):  # the last one: above the policy's limit
            self.refused(session, name, args)
        self.assertEqual((session.versions, store.PROPOSALS), ({}, []))

    # the desk before
    def test_an_old_session_settles_the_claim_with_the_old_quote(self):
        for version in (old_desk.just_resume, old_desk.leave_it_to_claude):
            store.reset()
            self.assertIn("read again: nothing; it used version 1", version(self.client))
            self.assertEqual([p["total"] for p in store.PROPOSALS], [5200.00])
            self.assertNotIn("9,800", self.sent())  # nothing that Claude was sent shows the new quote

    def test_in_one_conversation_the_second_settlement_sees_the_first(self):
        old_desk.one_after_the_other(self.client)
        self.assertIn("one settlement: repair", json.dumps(self.client.requests[-1]["messages"]))
        self.assertEqual([(p["days"], p["total"]) for p in store.PROPOSALS], [(30, 12800.00), (30, 17000.00)])

    # the Agent SDK
    def test_a_fork_in_the_sdk_is_a_resume_with_an_id_of_its_own(self):
        self.assertEqual(sdk_options(FORK, "abc"), {"resume": "abc", "fork_session": True})
        self.assertEqual((sdk_options(RESUME, "abc"), sdk_options(NAME_CHANGES, "abc")), ({"resume": "abc"},) * 2)
        self.assertEqual(sdk_options(FRESH, "abc"), {})


if __name__ == "__main__":
    unittest.main()
