"""C4.1: every claim in the new descriptions is true of the code behind the tools."""

import json
import tempfile
import unittest
from pathlib import Path

from agent.explore import QUESTIONS
from evals.noise import COMMENT, DEFINITION, LONGER, OTHER, QUOTED, USE, sort_matches, what_it_is
from mcp_server.code_index import ROOT, text_files
from mcp_server.search_tools import MOST, call_tool, matches_in
from mcp_server.tool_descriptions import AFTER, DEFINED, FIELD, TEXT, USED


def places(tool: str, value: str, root=ROOT) -> list[str]:
    result = call_tool(tool, {FIELD[tool]: value}, root)
    assert not result["isError"], result
    return [f"{m['file'].split('/', 1)[1]}:{m['line']}" for m in matches_in(result)]


def error(tool: str, value, root=ROOT) -> str:
    return json.loads(call_tool(tool, {FIELD[tool]: value}, root)["content"][0]["text"])["error"]


class SearchToolsTest(unittest.TestCase):
    def test_the_labelled_tool_finds_the_places_listed_by_hand(self):
        for item in QUESTIONS:
            self.assertEqual(sorted("teamcal/" + p for p in places(item["tool"], item["name"])), sorted(item["places"]))

    def test_the_text_search_brings_back_every_kind_of_noise(self):
        matches = matches_in(call_tool(TEXT, {"pattern": "UserService"}))
        self.assertEqual(sort_matches(matches, "UserService", text_files(ROOT)),
                         {USE: 6, DEFINITION: 1, LONGER: 4, COMMENT: 2, QUOTED: 3, OTHER: 1})

    def test_a_use_wins_when_a_line_holds_two_kinds(self):
        source = 'class Big(Big1):  # Big\n    """Big\n    Big"""\n    x = Big(1)  # Big\n'
        self.assertEqual(what_it_is(source, "Big"), {1: DEFINITION, 2: QUOTED, 3: QUOTED, 4: USE})

    def test_upper_and_lower_case_count(self):
        self.assertIn("Did you mean UserService?", error(USED, "userservice"))
        self.assertIn("Did you mean UserService?", error(DEFINED, "USERSERVICE"))
        self.assertEqual(places(TEXT, "userservice"), [])
        self.assertEqual(len(places(TEXT, "(?i)userservice")), 17)

    def test_an_unknown_name_is_an_error_and_an_unused_one_is_not(self):
        self.assertIn("called 'PaymentClient'", error(USED, "PaymentClient"))
        self.assertIn("called 'sqlite3'", error(USED, "sqlite3"))  # a library, not defined here
        self.assertEqual(places(USED, "invite"), [])  # defined, and nobody calls it

    def test_a_method_and_a_name_with_two_meanings_say_what_to_do(self):
        self.assertIn("grep_files with \\.deactivate\\(", error(USED, "deactivate"))
        self.assertEqual(places(TEXT, "\\.deactivate\\("), ["admin.py:13"])
        self.assertIn("teamcal.sign_in, teamcal.sign_in.sign_in", error(USED, "sign_in"))  # a module and its function
        self.assertEqual(places(USED, "teamcal.sign_in.sign_in"), [])

    def test_a_missing_or_wrong_input_comes_back_as_an_error(self):
        for tool in FIELD:
            for value in (None, "", "  ", 7, ["UserService"]):
                self.assertIn(f"needs {FIELD[tool]}", error(tool, value))
        self.assertTrue(call_tool(USED, None)["isError"])
        self.assertTrue(call_tool("Grep", {"pattern": "x"})["isError"])
        self.assertIn("not a valid regular expression", error(TEXT, "UserService("))

    def test_a_careless_pattern_sends_back_50_lines_and_the_total(self):
        data = json.loads(call_tool(TEXT, {"pattern": "."})["content"][0]["text"])
        self.assertEqual(len(data["matches"]), MOST)
        self.assertGreater(data["total"], MOST)
        self.assertIn(f"{MOST} at most", next(t["description"] for t in AFTER if t["name"] == TEXT))

    def test_uses_are_followed_through_every_kind_of_import(self):
        code = {
            "__init__.py": "from .core import Store\n",  # passed on: `from app import Store` works too
            "core.py": "class Store:\n    pass\n\n\nclass StoreError(Exception):\n    pass\n",
            "a.py": "from app import Store as S\n\nshelf = S()\n",
            "b.py": "import app.core as core\n\n\ndef open_it(kind=core.Store):\n    return kind()\n",
            "c.py": "from .core import *\n\nshelf = Store()\n",
            "d.py": "import app.core\n\nif True:\n    shelf = app.core.Store()\n",
            # The Store inside use() is its own argument, not the class.
            "e.py": "from app.core import (\n    StoreError,\n    Store,\n)\n\n\ndef use(Store):\n    return Store()\n",
            "f.py": "name = 'Store'  # Store\nStore = None\n",  # another Store, and the word in quotes
            # The Store in the brackets and the one in inner() are their own variables. The last line uses the class.
            "g.py": "from app.core import Store\n\n\ndef all_of(names):\n    texts = [Store for Store in names]\n\n"
                    "    def inner():\n        Store = 1\n        return Store\n    return texts, inner, Store()\n",
        }
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder, "app")
            root.mkdir()
            for name, source in code.items():
                (root / name).write_text(source, encoding="utf-8")
            self.assertIn("app.core.Store, app.f.Store", error(USED, "Store", root))
            self.assertEqual(places(USED, "app.core.Store", root),
                             ["__init__.py:1", "a.py:1", "a.py:3", "b.py:4", "c.py:1", "c.py:3", "d.py:4", "e.py:3",
                              "g.py:1", "g.py:10"])
            self.assertEqual(places(USED, "core", root),
                             ["__init__.py:1", "b.py:1", "b.py:4", "c.py:1", "d.py:1", "d.py:4", "e.py:1", "g.py:1"])
            (root / "broken.py").write_text("def half(:\n", encoding="utf-8")
            self.assertIn("broken.py", error(USED, "core", root))


if __name__ == "__main__":
    unittest.main()
