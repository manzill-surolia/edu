"""C5.1: every category is defined with code, every dismissed pattern has a rule, and all of it reaches Claude."""

import json
import re
import tempfile
import unittest
from pathlib import Path

from review.command import NEW_PROMPT, OLD_PROMPT, build_command, ci_differences
from review.standards import ROOT, categories, dismissed, for_claude, gaps, history


def without(text: str, rule: str) -> str:
    """The standards with one ### section taken out."""
    return re.sub(rf"^### {rule}\n.*?(?=^#)", "", text, flags=re.S | re.M)


class StandardsTest(unittest.TestCase):
    def test_no_category_and_no_dismissed_pattern_is_without_a_rule(self):
        self.assertEqual(gaps(for_claude()), [])
        self.assertEqual(sum(dismissed(history()).values()), 7)

    def test_a_missing_rule_is_a_gap(self):
        text = for_claude()
        self.assertEqual(gaps(without(text, "express_middleware")), ["express_middleware: people dismiss it, but no rule leaves it out"])
        self.assertEqual(gaps(without(text, "race_condition")), ["race_condition: a category in the schema, but not defined"])
        self.assertIn("style: defined, but not a category in the schema", gaps(text.replace("## Never report\n", "")
                      .replace("## Always report", "## Always report\n\n### style\n\nIndentation.\n")))

    def test_a_rule_needs_code(self):
        text = for_claude()
        no_code = re.sub(r"```javascript\n.*?```", "", text, flags=re.S)
        self.assertEqual(sum("no code example" in gap for gap in gaps(no_code)), len(re.findall(r"^### ", text, re.M)))

    def test_the_conventions_go_along_and_the_notes_for_people_do_not(self):
        text = for_claude()
        self.assertIn("Errors go to the error middleware", text)
        self.assertNotIn("@../CONVENTIONS.md", text)
        self.assertNotIn("<!--", text)

    def test_missing_conventions_stop_the_run(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "CLAUDE.md"
            path.write_text("# Standards\n\n@../NOT_THERE.md\n", encoding="utf-8")
            with self.assertRaises(SystemExit) as stop:
                for_claude(path)
        self.assertIn("NOT_THERE.md is missing", str(stop.exception))

    def test_code_examples_are_not_changed(self):
        code = "```ts\n@Injectable\nclass A {} <!-- kept -->\n```"
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "CLAUDE.md"
            path.write_text(f"<!-- gone -->\n{code}\n", encoding="utf-8")
            self.assertEqual(for_claude(path), code)

    def test_the_conventions_are_true_in_the_api(self):
        express = json.loads((ROOT / "api" / "package.json").read_text(encoding="utf-8"))["dependencies"]["express"]
        self.assertGreaterEqual(int(re.search(r"\d+", express)[0]), 5)  # Express 4 loses errors of async handlers
        app = (ROOT / "api" / "app.js").read_text(encoding="utf-8")
        order = [app.index(part) for part in ("app.use('/api', requireStaff)", "readdirSync(routes)", "(err, req, res, next)")]
        self.assertEqual(order, sorted(order))


class CommandTest(unittest.TestCase):
    def test_the_old_and_the_new_command_differ_in_the_criteria_only(self):
        old, new = build_command(OLD_PROMPT), build_command(NEW_PROMPT, "the standards")
        self.assertEqual([word for word in new if word not in old], [NEW_PROMPT, "--append-system-prompt", "the standards"])
        self.assertEqual([word for word in old if word not in new], [OLD_PROMPT])

    def test_the_ci_job_runs_the_command_that_was_compared(self):
        self.assertEqual(ci_differences(build_command(NEW_PROMPT, for_claude())), [])
        self.assertIn("--append-system-prompt", ci_differences(build_command(OLD_PROMPT)))

    def test_the_schema_has_a_closed_list_and_ends_with_a_short_field(self):
        issue = json.loads(build_command(NEW_PROMPT)[-1])["properties"]["issues"]["items"]
        self.assertNotIn("style", categories())
        self.assertEqual(list(issue["properties"])[-1], "severity")
        self.assertEqual(sorted(issue["required"]), sorted(issue["properties"]))


if __name__ == "__main__":
    unittest.main()
