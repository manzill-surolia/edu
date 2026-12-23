"""C2.5: the numbers in front of the lines are the new file's own, and only lines the diff shows can take a comment."""

import re
import unittest

from ci.claude_cli import ROOT
from ci.diff_lines import read_diff
from demo import pull_request_87 as demo


def diff_of(*lines: str) -> str:
    return "\n".join(["diff --git a/q.sql b/q.sql", "--- a/q.sql", "+++ b/q.sql", *lines]) + "\n"


class DiffLinesTest(unittest.TestCase):
    def test_every_number_is_the_line_in_the_file(self):
        numbered, shown = read_diff(demo.DIFF)
        path, seen = "", set()
        for text in numbered.splitlines():
            if text.startswith("+++ b/"):
                path = text[6:]
                lines = (ROOT / path).read_text(encoding="utf-8").splitlines()
            elif m := re.match(r" *(\d+) [ +](.*)", text):
                self.assertEqual(lines[int(m[1]) - 1], m[2])
                seen.add((path, int(m[1])))
        self.assertEqual(seen, shown)

    def test_lines_and_files_outside_the_diff_are_not_shown(self):
        shown = read_diff(demo.DIFF)[1]
        self.assertIn(("src/api/bookings.js", 24), shown)
        self.assertNotIn(("src/api/bookings.js", 2), shown)  # above the block
        self.assertNotIn(("src/lib/db.js", 6), shown)  # another file

    def test_removed_and_added_lines_that_look_like_file_names(self):
        # "-- old" removed is "--- old" in the diff, and "++ new" added is "+++ new".
        numbered, shown = read_diff(diff_of("@@ -1,3 +1,3 @@", " SELECT 1;", "--- old", "+++ new", " SELECT 2;"))
        self.assertEqual(shown, {("q.sql", 1), ("q.sql", 2), ("q.sql", 3)})
        self.assertIn("    2 +++ new", numbered)

    def test_two_blocks_a_deleted_file_and_a_missing_line_end(self):
        text = diff_of("@@ -1 +1 @@", "-a", "+b", "\\ No newline at end of file")
        text += diff_of("@@ -9,0 +10,2 @@", "+c", "+d").replace("q.sql", "r s.sql\t")  # git puts a tab after a name with a space
        text += "diff --git a/old.js b/old.js\n--- a/old.js\n+++ /dev/null\n@@ -1,2 +0,0 @@\n-x\n-y\n"
        self.assertEqual(read_diff(text)[1], {("q.sql", 1), ("r s.sql", 10), ("r s.sql", 11)})

    def test_an_empty_diff_shows_nothing(self):
        self.assertEqual(read_diff("")[1], set())


if __name__ == "__main__":
    unittest.main()
