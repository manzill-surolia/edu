"""S2.4: open decisions or many files need a plan, one clear change doesn't."""

import json
import unittest

from checks.config_reader import PROJECT
from workflow.plan_or_direct import choose, files_using, what_to_type


class PlanOrDirectTest(unittest.TestCase):
    def setUp(self):
        self.tickets = {t["id"]: t for t in json.loads((PROJECT / "demo" / "tickets.json").read_text(encoding="utf-8"))}

    def mode(self, ticket_id: str) -> str:
        ticket = self.tickets[ticket_id]
        return choose(ticket, files_using(ticket["uses"]))[0]

    def test_each_ticket_gets_the_right_start(self):
        self.assertEqual({t: self.mode(t) for t in self.tickets},
                         {"PAR-101": "direct", "PAR-102": "plan", "PAR-103": "plan", "PAR-104": "explore"})

    def test_one_file_still_needs_a_plan_when_decisions_are_open(self):
        self.assertEqual(len(files_using(self.tickets["PAR-103"]["uses"])), 1)
        self.assertEqual(self.mode("PAR-103"), "plan")

    def test_many_files_need_a_plan_even_when_all_is_decided(self):
        decided = self.tickets["PAR-102"] | {"open_choices": []}
        self.assertEqual(choose(decided, files_using(decided["uses"]))[0], "plan")

    def test_a_plan_starts_with_the_permission_mode_flag(self):
        self.assertIn("--permission-mode plan", what_to_type("plan", self.tickets["PAR-102"]))


if __name__ == "__main__":
    unittest.main()
