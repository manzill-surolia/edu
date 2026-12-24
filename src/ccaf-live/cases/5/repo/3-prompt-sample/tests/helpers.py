"""Shared by the tests: the pull requests of the sample, one test file as text, and a client that gives fixed answers."""

import json
from types import SimpleNamespace

from claude_env import ScriptedClient, reply, text
from pull_requests.backlog import backlog
from refine.sample import pick

PULLS = backlog()
SAMPLE = pick(PULLS)
LOGIN, REFUNDS, PAYMENTS, REPORTS, JOURNAL = SAMPLE


def file_with(*methods: str, imports: str = "") -> str:
    """A generated file with these tests. Each one is given as "name: statement; statement"."""
    head = ("import unittest\nfrom decimal import Decimal\n"
            "from billing.journal import book\nfrom billing.login import login\nfrom billing.payments import pay\n"
            "from billing.refunds import refund\nfrom billing.reports import orders_of_day\n"
            f"from billing.tests.fixtures import create_invoice, create_order, create_user\n{imports}\n")
    body = "".join(f"\n    def test_{name}(self):\n        {code.strip()}\n" for name, code in (one.split(":", 1) for one in methods))
    return f"{head}\nclass Generated(unittest.TestCase):{body or ' pass'}"


def answer(code: str, stop_reason: str = "end_turn"):
    return reply(stop_reason, text(json.dumps({"code": code})))


def always(item) -> ScriptedClient:
    """A client that gives the same answer to every request, or runs the same function."""
    return ScriptedClient([item] * 100)


def with_batches(client, results=()):
    """The client, plus a stand-in for client.messages.batches that writes down what is sent."""
    client.sent = []
    client.messages.batches = SimpleNamespace(
        create=lambda requests: client.sent.append(requests) or SimpleNamespace(id="msgbatch_1"), results=lambda _: iter(results))
    return client
