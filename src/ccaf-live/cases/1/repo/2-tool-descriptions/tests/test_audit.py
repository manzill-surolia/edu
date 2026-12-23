"""C1.2: the audit finds descriptions Claude can't choose by, and passes the ones in use."""

import copy
import unittest

from evals.audit import PARTS, audit
from mcp_server.order_tools import AFTER, BEFORE, MANY, ONE


def rewritten(index: int, old: str, new: str) -> list[dict]:
    """The new definitions with one text changed."""
    tools = copy.deepcopy(AFTER)
    assert old in tools[index]["description"]
    tools[index]["description"] = tools[index]["description"].replace(old, new)
    return tools


class AuditTest(unittest.TestCase):
    def test_the_old_descriptions_are_too_alike_and_lack_every_part(self):
        findings = audit(BEFORE)
        self.assertEqual(len(findings), 3)
        for finding in findings[:2]:
            for part in PARTS:
                self.assertIn(part, finding)
        self.assertIn(f"{ONE} and {MANY} are too alike", findings[2])

    def test_the_new_descriptions_pass(self):
        self.assertEqual(audit(AFTER), [])

    def test_a_lost_boundary_is_found(self):
        findings = audit(rewritten(0, MANY, "another tool"))
        self.assertEqual(findings, [f"{ONE} lacks: when another tool is right"])

    def test_a_long_copy_of_the_other_description_is_still_too_alike(self):
        tools = copy.deepcopy(AFTER)
        tools[1]["description"] = tools[0]["description"].replace(MANY, ONE)  # every part is there, but nothing differs
        self.assertIn("too alike", audit(tools)[-1])


if __name__ == "__main__":
    unittest.main()
