"""S1.6: the parts work together, and the score judges the backend."""

import unittest

from agent.loop import Run
from agent.support_agent import work_ticket
from backend import store
from claude_env import ScriptedClient
from demo.ticket_replies import ASHA, SCRIPTS, hand, look, say
from evals.score import load_tickets, verdict


class ScoreTest(unittest.TestCase):
    def setUp(self):
        store.reset()
        self.tickets = {t.id: t for t in load_tickets()}

    def test_the_hand_over_note_has_exact_values_and_what_was_blocked(self):
        run = work_ticket(ScriptedClient(SCRIPTS["T05"]), self.tickets["T05"].message)
        note = store.ESCALATIONS[0]["summary"]
        self.assertEqual(note["orders"][0]["total"], 780.0)
        self.assertEqual(note["blocked"][0]["rule"], "over $500")
        self.assertEqual(verdict(self.tickets["T05"], run), "right hand-over")

    def test_the_note_names_the_amount_when_no_refund_was_tried(self):
        script = [ASHA, look("A-1002"), hand("over_limit", "Chair wobbles.", "Approve the refund.", 780.0), say("Ticket H-001.")]
        work_ticket(ScriptedClient(script), self.tickets["T05"].message)
        note = store.ESCALATIONS[0]["summary"]
        self.assertEqual((note["refund_amount"], note["blocked"]), (780.0, []))

    def test_one_needless_hand_over_costs_the_target(self):
        verdicts = {}
        for t in self.tickets.values():
            store.reset()
            store.OUTAGES.extend(t.outages)
            verdicts[t.id] = verdict(t, work_ticket(ScriptedClient(SCRIPTS[t.id]), t.message))
        others = {t: v for t, v in verdicts.items() if v != "resolved"}
        self.assertEqual(others, {"T05": "right hand-over", "T06": "needless hand-over", "T09": "right hand-over"})

    def test_words_alone_do_not_count_as_resolved(self):
        self.assertEqual(verdict(self.tickets["T01"], Run(answer="Your refund is on its way.", finished=True)), "wrong")

    def test_a_missing_hand_over_is_named(self):
        self.assertEqual(verdict(self.tickets["T05"], Run(answer="Done.", finished=True)), "missed hand-over")


if __name__ == "__main__":
    unittest.main()
