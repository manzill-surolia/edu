"""C2.2: with context: fork the reading stays in the subagent, and only an answer that can be checked comes back."""

import unittest
from dataclasses import replace

from checks.discovery import menu
from checks.forked_skill import ask, check_summary, read_summary, run_skill, size
from checks.read_tools import run_tool, source_files
from claude_env import ScriptedClient, reply, text, tool_use
from demo import loans_session as demo
from laptops.team import after

SKILL = menu(after()[0])["analyze-codebase"]
INLINE = replace(SKILL, fields={**SKILL.fields, "context": ""})
CODE = "SELECT id, blocked FROM members"  # a line that is in three files of src/


class ForkedSkillTest(unittest.TestCase):
    def run_it(self, skill, script=demo.SCRIPT):
        chat, client = list(demo.EARLIER), ScriptedClient(script)
        return run_skill(client, skill, demo.AREA, chat), chat, client

    def test_the_team_skill_asks_for_a_fork_in_a_read_only_agent(self):
        self.assertEqual((SKILL.fields["context"], SKILL.fields["agent"]), ("fork", "Explore"))

    def test_without_a_fork_every_file_lands_in_your_conversation(self):
        run, chat, _ = self.run_it(INLINE)
        self.assertIs(run.conversation, chat)
        self.assertIn(CODE, str(chat))

    def test_with_a_fork_one_message_comes_back(self):
        run, chat, _ = self.run_it(SKILL)
        self.assertEqual(chat[:-1], demo.EARLIER)
        self.assertIn(run.answer, chat[-1]["content"])
        self.assertNotIn(CODE, str(chat))
        self.assertIn(CODE, str(run.conversation))

    def test_the_subagent_sees_the_skills_text_and_none_of_your_messages(self):
        run, _, client = self.run_it(SKILL)
        self.assertIn("Area to look at first: loans", run.conversation[0]["content"])
        self.assertNotIn("unpaid fines", str(client.requests))

    def test_the_next_message_sends_less_after_a_fork(self):
        sent = {}
        for skill in (INLINE, SKILL):
            _, chat, client = self.run_it(skill)
            sent[skill.fields["context"]], answer = ask(client, chat, demo.QUESTION)
            self.assertIn("findMember()", answer)
        read = sum(size([m]) for m in self.run_it(SKILL)[0].conversation[1:-1])
        self.assertGreaterEqual(sent[""] - sent["fork"], read)  # all that was searched and read, and the skill's text

    def test_a_run_without_an_answer_says_so(self):
        for last in (reply("max_tokens", text('{"entry_points": [')), reply("refusal"), reply("end_turn"), reply("end_turn", text(" "))):
            run, chat, _ = self.run_it(SKILL, [last])
            self.assertIsNone(run.answer)
            self.assertIn("ended without an answer", chat[-1]["content"])

    def test_the_summary_agrees_with_the_code(self):
        run, _, _ = self.run_it(SKILL)
        self.assertEqual(check_summary(read_summary(run.answer)), [])
        copies = read_summary(run.answer)["key_findings"][1]["files"]
        self.assertEqual(copies, ["src/api/loans.ts", "src/api/reminders.ts", "src/api/reservations.ts"])

    def test_a_wrong_summary_is_found(self):
        good = {"entry_points": ["src/server.ts"], "total_files": len(source_files()),
                "key_findings": [{"finding": "x", "files": ["src/lib/db.ts"]}]}
        self.assertEqual(check_summary(good), [])
        for wrong in ({"total_files": 247}, {"total_files": None}, {"entry_points": ["src/main.ts"]}, {"entry_points": None},
                      {"key_findings": []}, {"key_findings": "none"}, {"key_findings": ["x"]}, {"key_findings": [{"finding": "x"}]},
                      {"key_findings": [{"finding": "x", "files": ["src/userService.ts"]}]}):
            self.assertEqual(len(check_summary(good | wrong)), 1, wrong)
        self.assertIsNone(read_summary("I found nothing."))
        self.assertIsNone(read_summary(None))
        self.assertEqual(read_summary('```json\n{"total_files": 9}\n```'), {"total_files": 9})

    def test_the_tools_see_src_only_and_a_bad_input_is_an_error(self):
        for name, args in (("Read", {"file_path": ".env"}), ("Read", {"file_path": "src/../.env"}),
                           ("Read", {"file_path": "/etc/hosts"}), ("Read", {"file_path": None}), ("Read", None),
                           ("Grep", {"pattern": "("}), ("Glob", {}), ("Glob", {"pattern": " "}), ("Edit", {"file_path": "src/server.ts"})):
            answer, wrong = run_tool(name, args)
            self.assertTrue(wrong and answer, (name, args))
        self.assertEqual(run_tool("Grep", {"pattern": "no such text"}), ("no hits", False))  # a real answer, not an error
        self.assertEqual(run_tool("Glob", {"pattern": "**/*"})[0].splitlines(), source_files())

    def test_a_bad_call_goes_back_to_claude_as_an_error(self):
        script = [reply("tool_use", tool_use("t1", "Read", {"file_path": None})), reply("end_turn", text("{}"))]
        run, _, _ = self.run_it(SKILL, script)
        back = run.conversation[2]["content"][0]
        self.assertEqual((back["tool_use_id"], back["is_error"]), ("t1", True))


if __name__ == "__main__":
    unittest.main()
