"""Git shares the project level only, and the instructions fit the project."""

import contextlib
import io
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from checks.config_reader import PROJECT, visible_text
from checks.what_loads import enforced, load_at_launch, load_for_file, never_reach
from demo.config_session import LEGACY_FILE, PRIYA, TOM


def quietly(function, *args, **options):
    with contextlib.redirect_stdout(io.StringIO()):
        return function(*args, **options)


def names(files: list) -> list[str]:
    return [f.name for f in files]


class WhatLoadsTest(unittest.TestCase):
    def setUp(self):
        self.priya = quietly(load_at_launch, PRIYA)
        self.tom = quietly(load_at_launch, TOM, fresh_clone=True)

    def test_a_new_teammate_never_gets_the_personal_standard(self):
        missing = " ".join(never_reach(self.tom, self.priya))
        self.assertIn("API error", missing)
        self.assertNotIn("Named exports", missing)

    def test_an_import_can_import_again(self):
        self.assertIn("log-format.md", names(self.tom))

    def test_a_path_in_backticks_is_not_imported(self):
        self.assertIn("`@README.md`", visible_text(PROJECT / "CLAUDE.md"))
        self.assertNotIn("README.md", names(self.priya))

    def test_a_folder_file_waits_for_its_folder(self):
        folder_file = PROJECT / "legacy" / "CLAUDE.md"
        self.assertNotIn(folder_file, self.priya)
        self.assertEqual(quietly(load_for_file, LEGACY_FILE), [folder_file])
        self.assertEqual(quietly(load_for_file, "src/api/orders.ts"), [])

    def test_a_folder_file_brings_its_own_imports(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp).resolve()
            files = {"billing/CLAUDE.md": "- Follow @../docs/money.md\n", "docs/money.md": "- Cents, no floats.\n"}
            for name, text in files.items():
                (project / name).parent.mkdir()
                (project / name).write_text(text, encoding="utf-8")
            with mock.patch("checks.what_loads.PROJECT", project):
                self.assertEqual(names(quietly(load_for_file, "billing/invoice.ts")), ["CLAUDE.md", "money.md"])

    def test_a_prohibition_is_a_deny_rule_and_a_must_run_step_is_a_hook(self):
        rules = enforced(json.loads((PROJECT / ".claude" / "settings.json").read_text(encoding="utf-8")))
        self.assertIn("never with Claude's file tools: Read(./.env)", rules)
        self.assertTrue(any(r.startswith("after every Edit|Write: pnpm tsc --noEmit") for r in rules))

    def test_only_a_claude_md_loses_its_comments(self):
        self.assertNotIn("<!--", visible_text(PROJECT / "CLAUDE.md"))  # the memory docs promise this
        self.assertIn("<!--", visible_text(PROJECT / "docs" / "log-format.md"))  # and only for CLAUDE.md files
        self.assertNotIn("costs context in every session", visible_text(PROJECT / ".claude" / "rules" / "security.md"))  # a rule loses its frontmatter

    def test_every_file_the_instructions_name_exists(self):
        files = [PROJECT / "CLAUDE.md", PROJECT / "legacy" / "CLAUDE.md", *(PROJECT / "docs").glob("*.md"),
                 *(PROJECT / ".claude").rglob("*.md")]
        path = re.compile(r"\b(?:src|legacy|docs)/[\w./-]*\w\.\w+")
        named = {name for f in files for name in path.findall(f.read_text(encoding="utf-8"))}
        self.assertIn("src/testing/builders.ts", named)
        self.assertEqual([n for n in sorted(named) if not (PROJECT / n).is_file()], [])


if __name__ == "__main__":
    unittest.main()
