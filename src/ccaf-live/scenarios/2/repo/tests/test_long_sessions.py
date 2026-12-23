"""S2.6: exact facts survive in the notes, and the changed files decide how to go on."""

import json
import unittest

from demo.refund_session import COMPACT_SUMMARY, EXACT
from workflow.long_sessions import FINGERPRINTS, NOTES, changed_since, fork_commands, how_to_continue, read


class LongSessionsTest(unittest.TestCase):
    def test_the_notes_keep_what_a_summary_loses(self):
        self.assertTrue(all(e in read(NOTES) for e in EXACT))
        self.assertFalse(all(e in COMPACT_SUMMARY for e in EXACT))

    def test_only_the_file_a_colleague_changed_is_reported(self):
        self.assertEqual(changed_since(json.loads(read(FINGERPRINTS))), ["src/refunds/ledger.ts"])

    def test_a_deleted_file_counts_as_changed(self):
        self.assertEqual(changed_since({"src/refunds/gone.ts": "0"}), ["src/refunds/gone.ts"])

    def test_resume_and_name_the_file_or_start_fresh_from_the_notes(self):
        _, one = how_to_continue("bug", ["a.ts"], 4)
        name, most = how_to_continue("bug", ["a.ts", "b.ts", "c.ts"], 4)
        self.assertIn("--resume bug", one)
        self.assertIn("a.ts", one)
        self.assertNotIn("--resume", most)
        self.assertIn(NOTES, most)
        self.assertEqual(name, "bug-2")

    def test_each_fix_gets_its_own_fork_in_its_own_worktree(self):
        one, two = fork_commands("bug", {"fix-a": "one", "fix-b": "two"})
        self.assertTrue(all("--fork-session" in c for c in (one, two)))
        self.assertIn("git worktree add ../fix-a -b fix-a\ncd ../fix-a && claude --resume bug", one)
        self.assertIn("cd ../fix-b && ", two)


if __name__ == "__main__":
    unittest.main()
