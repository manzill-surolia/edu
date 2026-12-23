"""The shared agent loop: results go back in one message, and only a normal end with words counts as an answer."""

import unittest

from agent.loop import MAX_ROUNDS, run_agent
from claude_env import ScriptedClient, reply, text, tool_use
from descriptions.lookups import ok


def run(*replies):
    """One conversation with a tool that always works. Returns the run, the requests that went out and the tool's calls."""
    client, ran = ScriptedClient(list(replies)), []

    def call_tool(name, args):
        ran.append(name)
        return ok({"done": name})

    return run_agent(client, "Hello", system="", tools=[], call_tool=call_tool), client.requests, ran


class AgentLoopTest(unittest.TestCase):
    def test_all_results_of_one_reply_go_back_in_one_message(self):
        done, requests, ran = run(reply("tool_use", text("Looking."), tool_use("a", "one", {}), tool_use("b", "two", {})),
                                  reply("end_turn", text("Found it.")))
        self.assertEqual((ran, done.answer, done.finished), (["one", "two"], "Found it.", True))
        back = requests[1]["messages"][2]
        self.assertEqual((back["role"], [r["tool_use_id"] for r in back["content"]]), ("user", ["a", "b"]))

    def test_a_cut_off_reply_runs_no_tool_and_is_no_answer(self):
        done, _, ran = run(reply("max_tokens", text("The limit is"), tool_use("a", "one", {})))
        self.assertEqual((ran, done.finished, done.answer), ([], False, "[no answer: max_tokens]"))

    def test_an_end_without_words_is_no_answer(self):
        done, _, _ = run(reply("tool_use", tool_use("a", "one", {})), reply("end_turn"))
        self.assertEqual((done.finished, done.answer), (False, "[no answer: end_turn]"))

    def test_a_choice_for_the_first_request_stays_with_the_first_request(self):
        client = ScriptedClient([reply("tool_use", tool_use("a", "one", {})), reply("end_turn", text("Done."))])
        run_agent(client, "Hello", system="", tools=[], call_tool=lambda *_: ok({}), first_choice={"type": "tool", "name": "one"})
        self.assertEqual([r.get("tool_choice") for r in client.requests], [{"type": "tool", "name": "one"}, None])  # or it never ends

    def test_a_run_that_never_ends_is_stopped(self):
        done, requests, _ = run(*[reply("tool_use", tool_use(f"t{i}", "one", {})) for i in range(MAX_ROUNDS + 5)])
        self.assertEqual((done.finished, done.stopped_by, len(requests)), (False, "round limit", MAX_ROUNDS))

    def test_a_job_of_many_small_steps_can_have_more_rounds(self):
        client = ScriptedClient([reply("tool_use", tool_use(f"t{i}", "one", {})) for i in range(MAX_ROUNDS)] + [reply("end_turn", text("Done."))])
        done = run_agent(client, "Hello", system="", tools=[], call_tool=lambda *_: ok({}), max_rounds=MAX_ROUNDS + 1)
        self.assertEqual((done.finished, len(done.calls)), (True, MAX_ROUNDS))


if __name__ == "__main__":
    unittest.main()
