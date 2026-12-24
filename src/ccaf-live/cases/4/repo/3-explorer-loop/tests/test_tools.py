"""C4.3: the tools only look inside the codebase, and a failed call says what to do instead."""

import ast
import unittest

from agent.prompts import SYSTEM
from agent.tools import ROOT, TOOLS, call_tool, files
from evals.flow_check import FLOW


class Tools(unittest.TestCase):
    def test_grep_finds_text_and_glob_finds_names(self):
        self.assertEqual({m["file"] for m in call_tool("Grep", {"pattern": '"/login"'})["matches"]}, {"main.py", "web/bookings.py"})
        self.assertEqual(call_tool("Glob", {"pattern": "**/log*.py"}), {"files": ["web/login.py"]})
        self.assertEqual(call_tool("Glob", {"pattern": "reports/**"}), {"files": ["reports/__init__.py", "reports/sales.py"]})
        only = call_tool("Grep", {"pattern": "db\\.run", "path": "accounts/sessions.py"})["matches"]
        self.assertEqual({m["file"] for m in only}, {"accounts/sessions.py"})

    def test_read_starts_where_it_is_told(self):
        part = call_tool("Read", {"file_path": "accounts/users.py", "offset": 64, "limit": 1})
        self.assertEqual((part["first"], part["lines"]), (64, ["def find_by_email(email):"]))

    def test_nothing_outside_the_codebase_is_read(self):
        for path in ("../../.env.example", "../../CLAUDE.md", str(ROOT.parents[1] / "CLAUDE.md"), ".."):
            self.assertIn("outside the codebase", call_tool("Read", {"file_path": path})["error"])
            self.assertIn("outside the codebase", call_tool("Grep", {"pattern": "KEY", "path": path})["error"])
        for pattern in ("../../*", "web/../../*", str(ROOT.parents[1] / "*")):
            self.assertIn("inside the codebase", call_tool("Glob", {"pattern": pattern})["error"])

    def test_no_match_is_an_answer_but_no_such_file_is_an_error(self):
        self.assertEqual(call_tool("Grep", {"pattern": "oauth"}), {"matches": []})
        self.assertIn("Glob", call_tool("Grep", {"pattern": "login", "path": "web/oauth.py"})["error"])
        self.assertIn("Glob", call_tool("Read", {"file_path": "web/oauth.py"})["error"])

    def test_a_wrong_input_comes_back_as_an_error(self):
        wrong = [("Grep", None), ("Grep", {}), ("Grep", {"pattern": None}), ("Grep", {"pattern": " "}), ("Grep", {"pattern": "("}),
                 ("Grep", {"pattern": 7}), ("Grep", {"pattern": "a", "folder": "web"}), ("Read", {"file_path": ["web/login.py"]}),
                 ("Read", {"file_path": "web/login.py", "offset": 0}), ("Read", {"file_path": "web/login.py", "offset": "3"}),
                 ("Read", {"file_path": "web/login.py", "offset": True}), ("Read", {"file_path": "web/login.py", "offset": 999}),
                 ("Read", {"file_path": "web"}), ("Read", {"file_path": "web/\0"}), ("Bash", {"command": "ls"})]
        for name, args in wrong:
            with self.subTest(tool=name, args=args):
                self.assertGreater(len(call_tool(name, args)["error"]), 10)
        self.assertIn("matches", call_tool("Grep", {"pattern": "login", "path": None}))  # null: not given

    def test_no_tool_can_change_something(self):
        self.assertEqual([tool["name"] for tool in TOOLS], ["Grep", "Glob", "Read"])


class TheText(unittest.TestCase):
    def test_the_prompt_is_the_rule_without_its_frontmatter(self):
        self.assertTrue(SYSTEM.startswith("# Exploring the code"))
        self.assertNotIn("C4.3", SYSTEM)
        self.assertNotIn("paths:", SYSTEM)

    def test_the_labelled_flow_is_in_the_code(self):
        for step in FLOW:
            tree = ast.parse(files(ROOT)[step["file"]].read_text(encoding="utf-8"))
            function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == step["function"])
            called = {getattr(n.func, "id", getattr(n.func, "attr", "")) for n in ast.walk(function) if isinstance(n, ast.Call)}
            self.assertLessEqual(set(step["calls"]), called, step["file"])


if __name__ == "__main__":
    unittest.main()
