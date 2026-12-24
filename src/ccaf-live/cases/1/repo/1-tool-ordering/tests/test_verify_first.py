"""No order look-up and no refund before get_customer has verified the customer by email."""

import unittest

from agent.loop import run_agent
from agent.options import GUARDED, PREFIX, RECORDED, hooks_for
from agent.prompts import SYSTEM
from backend import store
from claude_env import ScriptedClient
from demo import refund_request as demo
from hooks.verify_first import VerifyFirst
from mcp_server.tools import TOOLS, call_tool


def ask(guard: VerifyFirst, tool: str, **args) -> str:
    """What the hook says to one call: "deny" or "no opinion"."""
    event = {"tool_name": PREFIX + tool, "tool_input": args}
    return guard.before_tool(event).get("hookSpecificOutput", {}).get("permissionDecision", "no opinion")


def verify(guard: VerifyFirst, **who) -> None:
    result = call_tool("get_customer", {"email": None, "name": None} | who)
    guard.after_tool({"tool_name": PREFIX + "get_customer", "tool_response": result["content"]})


def run(script: list, guard: VerifyFirst | None):
    client = ScriptedClient(script)
    done = run_agent(client, demo.REQUEST, system=SYSTEM, tools=TOOLS, call_tool=call_tool,
                     hooks=hooks_for(guard) if guard else None)
    return done, client


class VerifyFirstTest(unittest.TestCase):
    def setUp(self):
        store.reset()
        self.guard = VerifyFirst()

    def test_a_refund_before_verification_is_denied(self):
        self.assertEqual(ask(self.guard, "process_refund", customer_id="C-102", order_id="A-2002", amount=64.0), "deny")
        self.assertEqual(ask(self.guard, "lookup_order", order_id="A-2002"), "deny")
        verify(self.guard, email="jsmith.home@example.com")
        self.assertEqual(ask(self.guard, "lookup_order", order_id="A-2002"), "no opinion")
        self.assertEqual(ask(self.guard, "process_refund", customer_id="C-102", order_id="A-2002", amount=64.0), "no opinion")

    def test_a_name_verifies_nobody(self):
        verify(self.guard, name="John Smith")  # two customers have this name
        self.assertIsNone(self.guard.verified)
        verify(self.guard, name="Mei Tanaka")  # one match, but by name
        self.assertIsNone(self.guard.verified)

    def test_a_match_by_name_shows_no_email(self):
        by_name = call_tool("get_customer", {"email": None, "name": "John Smith"})["content"][0]["text"]
        self.assertIn("C-101", by_name)
        self.assertNotIn("@", by_name)  # or Claude could verify a customer who only gave a name

    def test_a_verified_customer_gets_only_their_own_order(self):
        verify(self.guard, email="jsmith.home@example.com")  # C-102
        self.assertEqual(ask(self.guard, "lookup_order", order_id="A-2001"), "deny")  # C-101's order
        self.assertEqual(ask(self.guard, "process_refund", customer_id="C-101", order_id="A-2002", amount=64.0), "deny")

    def test_the_hook_is_registered_for_the_guarded_tools_only(self):
        table = hooks_for(self.guard)
        self.assertEqual([m for m, _ in table["PreToolUse"]], [GUARDED])
        self.assertEqual([m for m, _ in table["PostToolUse"]], [RECORDED])
        self.assertNotRegex(PREFIX + "get_customer", GUARDED)  # or nobody could ever get verified

    def test_without_the_hook_the_wrong_customer_is_paid(self):
        run(demo.WITHOUT_HOOK, None)
        self.assertEqual([(r["customer_id"], r["order_id"]) for r in store.REFUNDS], [("C-101", "A-2002")])

    def test_with_the_hook_only_the_owner_is_paid(self):
        done, client = run(demo.SCRIPT, self.guard)
        self.assertEqual([(r["customer_id"], r["order_id"]) for r in store.REFUNDS], [("C-102", "A-2002")])
        self.assertEqual(done.blocked, ["process_refund"])
        # the blocked call went back as a tool_result with the id of its request, marked is_error
        results = []
        # Collect every part of the user messages whose content is a list, from the last request the client sent.
        for m in client.requests[-1]["messages"]:
            if m["role"] == "user" and isinstance(m["content"], list):
                results.extend(m["content"])
        back = next(r for r in results if r["tool_use_id"] == "t2")
        self.assertTrue(back["is_error"])
        self.assertIn("get_customer", back["content"][0]["text"])
        self.assertEqual(len(results), 5)  # every tool_use got its tool_result, the blocked one too


if __name__ == "__main__":
    unittest.main()
