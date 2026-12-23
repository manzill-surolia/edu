"""C2.3: in plan mode nothing is written, and only an approved plan ends it."""

import unittest

from claude_env import ScriptedClient, reply, text, tool_use
from choose.survey import load_shop
from demo import migration_session as demo
from session.loop import Session
from session.migrate import migrate

WRITE = {"file_path": "src/app.js", "content": "changed"}


def quiet(line: str) -> None:
    pass


class SessionTest(unittest.TestCase):
    def setUp(self):
        self.shop, self.before = load_shop(), load_shop()

    def run_script(self, *replies):
        client = ScriptedClient(list(replies))
        session, findings = migrate(client, self.shop, demo.START, demo.ANSWERS, quiet)
        return client, session, findings

    def results(self, client) -> list[dict]:
        return [part for m in client.requests[-1]["messages"] if m["role"] == "user" and isinstance(m["content"], list) for part in m["content"]]

    def test_plan_mode_blocks_a_write_and_direct_mode_does_not(self):
        for mode, content in (("plan", self.before["src/app.js"]), ("acceptEdits", "changed")):
            shop = load_shop()
            client = ScriptedClient([reply("tool_use", tool_use("t1", "Write", WRITE)), reply("end_turn", text("ok"))])
            self.assertEqual(Session(client, "", shop, mode).send("go"), "done")
            self.assertEqual(shop["src/app.js"], content)

    def test_the_whole_run_changes_nothing_before_the_approval_and_one_phase_after_it(self):
        client, session, findings = self.run_script(*demo.MIGRATION)
        self.assertEqual(findings, [])
        self.assertEqual(session.blocked, ["src/api/users.js"])
        self.assertEqual((session.mode, session.review.plans), ("acceptEdits", 2))
        changed = {name for name in self.shop if self.shop[name] != self.before.get(name)}
        self.assertEqual(changed, set(demo.PLAN_2["phases"][0]["files"]))

    def test_the_developers_answers_and_the_findings_go_back_to_claude(self):
        client, _, _ = self.run_script(*demo.MIGRATION)
        first, second = (next(r for r in self.results(client) if r["tool_use_id"] == i) for i in ("t7", "t10"))
        self.assertTrue(first["is_error"])
        self.assertIn("Users and sign-in move first", first["content"])
        self.assertIn("error-handler.js moves in phase 4, but phase 1 needs it", first["content"])
        self.assertFalse(second["is_error"])
        self.assertIn("Do phase 1 now and nothing else", second["content"])

    def test_the_first_plan_is_never_approved_unread(self):
        plan = tool_use("t1", "present_plan", demo.PLAN_2)
        _, session, findings = self.run_script(reply("tool_use", plan), reply("end_turn", text("I'll wait.")))
        self.assertIsNone(session.plan)
        self.assertIsNone(findings)
        self.assertEqual(self.shop, self.before)

    def test_a_write_in_the_same_message_as_the_plan_is_still_blocked(self):
        def both(n):
            return reply("tool_use", tool_use(f"p{n}", "present_plan", demo.PLAN_2), tool_use(f"w{n}", "Write", WRITE))
        end = reply("end_turn", text("done"))
        _, session, _ = self.run_script(both(1), both(2), end, end, end)
        self.assertEqual(session.blocked, ["src/app.js"] * 2)
        self.assertEqual(self.shop, self.before)

    def test_claude_is_reminded_once_when_it_shows_no_plan(self):
        end = reply("end_turn", text("Shall I start?"))
        client, _, findings = self.run_script(end, end)
        self.assertIsNone(findings)
        self.assertEqual([m["content"] for m in client.requests[-1]["messages"] if isinstance(m["content"], str)],
                         [demo.START, "You are still in plan mode. Show your plan with present_plan."])

    def test_findings_after_the_phase_go_back_to_claude(self):
        script = [*demo.MIGRATION[:6], reply("end_turn", text("Done!")), *demo.MIGRATION[6:]]  # "done", and nothing was written
        client, _, findings = self.run_script(*script)
        self.assertEqual(findings, [])
        sent = [m["content"] for m in client.requests[-1]["messages"] if isinstance(m["content"], str)]
        self.assertIn("POST /login: still on Express", sent[-1])

    def test_a_turn_that_ends_early_is_not_a_finished_phase(self):
        script = [*demo.MIGRATION[:-1], reply("max_tokens", text("Phase 1 is wri"))]
        self.assertEqual(self.run_script(*script)[2], ["Claude's turn ended early (stopped: max_tokens)"])

    def test_the_start_of_the_conversation_never_changes(self):
        sent = []

        def keep(answer):  # a copy of the messages as they are at this moment
            return lambda **request: sent.append(list(request["messages"])) or answer

        client, _, _ = self.run_script(*map(keep, demo.MIGRATION))
        for earlier, later in zip(sent, sent[1:]):
            self.assertEqual(later[:len(earlier)], earlier)
        self.assertEqual({(r["system"], str(r["tools"])) for r in client.requests}, {(client.requests[0]["system"], str(client.requests[0]["tools"]))})

    def test_bad_inputs_come_back_as_errors(self):
        calls = [("Write", {}), ("Write", {"file_path": None, "content": "x"}), ("Write", {"file_path": "src/../.env", "content": "x"}),
                 ("Write", {"file_path": ".env", "content": "x"}), ("Read", {"file_path": "src/nothing.js"}), ("Read", None),
                 ("Grep", {"pattern": "("}), ("Bash", {"command": "ls"}), ("present_plan", demo.PLAN_2)]
        client = ScriptedClient([reply("tool_use", *(tool_use(f"t{n}", *call) for n, call in enumerate(calls))), reply("end_turn", text("ok"))])
        Session(client, "", self.shop, "acceptEdits").send("go")
        self.assertEqual([r["is_error"] for r in self.results(client)], [True] * len(calls))
        self.assertEqual(self.shop, self.before)


if __name__ == "__main__":
    unittest.main()
