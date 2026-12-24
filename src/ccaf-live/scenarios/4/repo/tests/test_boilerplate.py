"""An existing file is never written, and a new one is checked."""

import unittest
from string import Template

from agent.boilerplate import TEMPLATE, guarded, request, write_module
from agent.coding_tools import CodingTools
from agent.loop import use_tool
from claude_env import ScriptedClient
from demo.boilerplate_replies import BLANKS, FIRST, FIXED, SCRIPT
from hooks.house_rules import problems_in

NEW = "shop/return_labels.py"


class BoilerplateTest(unittest.TestCase):
    def setUp(self):
        self.ws = CodingTools()
        self.hooks = guarded(self.ws)

    def write(self, file_path: str, content: str) -> str:
        return use_tool("Write", {"file_path": file_path, "content": content}, {"Write": self.ws.Write}, self.hooks)

    def test_an_existing_file_is_refused_and_unchanged(self):
        for name in ("run.py", "shop/pricing.py", str(self.ws.root / "run.py"), "shop/../run.py"):
            with self.assertRaisesRegex(PermissionError, "only adds new .py files"):
                self.write(name, "")
        self.assertEqual(self.ws.changes(), ([], []))

    def test_new_files_are_only_allowed_in_shop(self):
        for name in ("new.py", "shop/notes.txt", "../outside.py"):
            with self.assertRaises(PermissionError):
                self.write(name, "")

    def test_the_agent_hears_what_to_fix_and_may_fix_its_own_file(self):
        output = self.write(NEW, FIRST)
        self.assertIn("imports shop.compat", output)
        self.assertIn("no type hints", output)
        self.assertEqual(self.write(NEW, FIXED), f"{NEW} written")

    def test_every_form_of_the_forbidden_import_is_found(self):
        for line in ("import shop.compat", "import shop.compat as old", "from shop import compat",
                     "from shop.compat import calc", "from .compat import calc", "from . import compat"):
            self.assertEqual(len(problems_in(f'"""A module."""\n{line}\n')), 1, line)
        self.assertEqual(problems_in('"""A module."""\nimport shop.pricing\n'), [])

    def test_type_hints_are_checked_on_every_argument_but_self(self):
        label = '"""A module."""\nclass Label:\n    def __init__(self, zone: str%s) -> None:\n        self.zone = zone\n'
        self.assertEqual(problems_in(label % ""), [])
        self.assertEqual(problems_in(label % ", *, copies"), ["__init__ has no type hints"])

    def test_the_whole_run_adds_one_file_and_changes_none(self):
        write_module(ScriptedClient(SCRIPT), self.ws, request(**BLANKS), self.hooks)
        self.assertEqual(self.ws.changes(), ([], [NEW]))

    def test_a_blank_without_a_value_stops_the_request(self):
        with self.assertRaises(KeyError):
            request(module=NEW)

    def test_request_cuts_off_the_template_comment(self):
        template = TEMPLATE.read_text(encoding="utf-8")
        self.assertTrue(template.startswith("<!--"))
        self.assertIn("request() cuts off this comment", template)
        client = ScriptedClient(SCRIPT)
        write_module(client, self.ws, request(**BLANKS), self.hooks)
        sent = client.requests[0]["messages"][0]["content"]
        self.assertTrue(sent.startswith(f"Add {NEW} with "), sent)
        self.assertNotIn("<!--", sent)
        self.assertNotIn("cuts off this comment", sent)

    def test_new_module_puts_in_only_the_two_request_lines(self):
        # In Claude Code, /new-module runs tail on the template, so its last two lines must be the whole request.
        skill = (TEMPLATE.parents[1] / ".claude" / "skills" / "new-module" / "SKILL.md").read_text(encoding="utf-8")
        command = 'tail -n 2 "${CLAUDE_PROJECT_DIR}/templates/new_module.md"'
        self.assertIn(f"\n!`{command}`\n", skill)
        self.assertIn(f"\nallowed-tools: Bash({command})\n", skill)
        last_two = "\n".join(TEMPLATE.read_text(encoding="utf-8").splitlines()[-2:])
        self.assertNotIn("-->", last_two)
        self.assertEqual(Template(last_two).substitute(BLANKS), request(**BLANKS))


if __name__ == "__main__":
    unittest.main()
