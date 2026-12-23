"""S5.4: every file gets its own pass, and a finding is only posted or dropped on a sure verdict."""

import unittest

from review import multi_pass
from review.multi_pass import NO_VERDICT, route
from tests.helpers import sent_by


class MultiPassTest(unittest.TestCase):
    def setUp(self):
        self.calls = sent_by(multi_pass.main)

    def test_a_pass_per_file_then_one_across_then_the_check(self):
        files = ["shop/cart.py", "shop/discounts.py", "shop/payments.py"]
        seen = [[f for f in files if f"=== {f}" in stdin] for _, stdin in self.calls]
        self.assertEqual(seen, [files[:1], files[1:2], files[2:], files, files])

    def test_every_run_is_a_new_session(self):
        for cmd, _ in self.calls:
            self.assertFalse({"-c", "--continue", "-r", "--resume"} & set(cmd))

    def test_every_review_pass_gets_the_review_rules(self):
        for cmd, _ in self.calls[:4]:  # the fifth only checks what these four found
            self.assertIn("--append-system-prompt-file", cmd)

    def test_doubt_goes_to_a_person(self):
        self.assertEqual(route({"verdict": "confirmed", "confidence": "high"}), "post")
        self.assertEqual(route({"verdict": "rejected", "confidence": "high"}), "drop")
        self.assertEqual(route({"verdict": "rejected", "confidence": "medium"}), "ask a person")
        self.assertEqual(route(NO_VERDICT), "ask a person")


if __name__ == "__main__":
    unittest.main()
