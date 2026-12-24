"""C4.3: a long result is cut, and what was cut can always be fetched."""

import re
import tempfile
import unittest
from pathlib import Path

from agent.normalizer import MOST_MATCHES, WIDEST, normalize_output
from agent.tools import call_tool


def shown(text: str) -> set[int]:
    return {int(number) for number in re.findall(r"^(\d+)\t", text, re.M)}


class Normalizer(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / "long.py").write_text("\n".join(f"line {i}" for i in range(1, 1001)), encoding="utf-8")

    def send(self, name: str, args: dict, root=None) -> str:
        return normalize_output(name, call_tool(name, args, root or self.root))[0]

    def test_a_long_file_is_cut_to_sixty_lines_and_says_so(self):
        text = self.send("Read", {"file_path": "long.py"})
        self.assertLess(len(text.splitlines()), 100)
        self.assertEqual(shown(text), {*range(1, 51), *range(991, 1001)})
        self.assertIn("[lines 51-990 are left out. To see them, Read long.py with offset 51.]", text)

    def test_every_line_can_be_reached_by_following_the_notes(self):
        seen, offset, reads = set(), 1, 0
        while offset and reads < 50:
            text, reads = self.send("Read", {"file_path": "long.py", "offset": offset}), reads + 1
            seen |= shown(text)
            more = re.search(r"with offset (\d+)", text)
            offset = int(more[1]) if more else 0
        self.assertEqual(seen, set(range(1, 1001)))

    def test_sixty_lines_are_not_cut(self):
        text = self.send("Read", {"file_path": "long.py", "offset": 100, "limit": 60})
        self.assertEqual(shown(text), set(range(100, 160)))
        self.assertNotIn("left out", text)

    def test_grep_shows_twenty_matches_and_names_the_files_of_the_rest(self):
        text = normalize_output("Grep", call_tool("Grep", {"pattern": "db\\.run\\("}))[0]
        self.assertEqual(len(re.findall(r"^\S+:\d+: ", text, re.M)), MOST_MATCHES)
        self.assertTrue(text.startswith("25 matches"))
        for file, count in re.findall(r"(\S+\.py) \((\d+)\)", text):
            again = normalize_output("Grep", call_tool("Grep", {"pattern": "db\\.run\\(", "path": file}))[0]
            self.assertGreaterEqual(len(again.splitlines()) - 1, int(count))
            self.assertNotIn("left out", again)

    def test_one_huge_line_is_cut_too(self):
        (self.root / "packed.js").write_text("x" * 1_000_000, encoding="utf-8")
        for name, args in (("Read", {"file_path": "packed.js"}), ("Grep", {"pattern": "x", "path": "packed.js"})):
            self.assertLess(len(self.send(name, args)), WIDEST + 200)

    def test_the_result_of_the_tool_is_not_changed(self):
        result = call_tool("Read", {"file_path": "long.py"}, self.root)
        normalize_output("Read", result)
        self.assertEqual(len(result["lines"]), 1000)

    def test_an_empty_result_and_an_error_are_words(self):
        self.assertEqual(self.send("Grep", {"pattern": "nothing like it"}), "No matches found")
        self.assertEqual(self.send("Glob", {"pattern": "*.rb"}), "No files found")
        self.assertIn("There is no file", self.send("Read", {"file_path": "other.py"}))


if __name__ == "__main__":
    unittest.main()
