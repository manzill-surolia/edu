"""C2.5: the workflow, the program, the schema and CLAUDE.md say the same thing."""

import io
import json
import re
import shlex
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from ci import post_comments
from ci.claude_cli import ROOT, SCHEMA_FILE, review_command
from ci.review_pr import levels
from demo import pull_request_87 as demo

WORKFLOW = (ROOT / ".github" / "workflows" / "pr-review.yml").read_text(encoding="utf-8")
SCRIPTS = re.findall(r"run: \|\n((?: {10}.*\n)+)", WORKFLOW)


class WorkflowTest(unittest.TestCase):
    def test_the_workflow_runs_the_command_that_you_run_here(self):
        script = next(s for s in SCRIPTS if "claude -p" in s)
        there = shlex.split(script.replace("\\\n", " "))
        here = review_command()
        here[here.index("--json-schema") + 1] = f"$(cat {SCHEMA_FILE.relative_to(ROOT).as_posix()})"
        there[there.index("--model") + 1] = here[-1]  # .env may name another model on your computer
        self.assertEqual(there[:len(here)], here)
        self.assertEqual(there[len(here)], "<")

    def test_the_command_has_what_a_ci_job_needs(self):
        cmd = review_command()
        self.assertIn("-p", cmd)
        self.assertEqual(cmd[cmd.index("--output-format") + 1], "json")
        self.assertEqual(json.loads(cmd[cmd.index("--json-schema") + 1])["type"], "object")  # the text, not a file name
        self.assertNotIn("--bare", cmd)  # or .claude/CLAUDE.md would not load

    def test_no_text_of_a_pull_request_becomes_part_of_a_script(self):
        # GitHub puts ${{ ... }} into a script before the shell reads it. A branch or a file can be called $(rm -rf .)
        self.assertEqual(len(SCRIPTS), 2)
        for script in SCRIPTS:
            self.assertNotIn("${{", script)

    def test_claude_gets_no_github_token(self):
        steps = WORKFLOW.split("- name: ")
        with_key = [s for s in steps if "ANTHROPIC_API_KEY: ${{" in s]
        self.assertEqual(len(with_key), 1)
        self.assertNotIn("GITHUB_TOKEN: ${{", with_key[0])
        self.assertIn("persist-credentials: false", WORKFLOW)

    def test_claude_md_explains_every_level_of_the_schema(self):
        explained, allowed = levels()
        self.assertEqual(explained, allowed)
        self.assertEqual(explained, list(post_comments.LEVELS))

    def test_a_failed_run_turns_the_check_red_and_posts_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            for name in ("max_turns.json", "sign_in.json", "prompt_only.json", "", "no such file"):
                file = Path(folder) / "review-findings.json"
                file.unlink(missing_ok=True)
                if name != "no such file":
                    file.write_text(demo.scripted(name) if name else "", encoding="utf-8")
                with self.subTest(name=name), mock.patch.object(sys, "argv", ["post_comments", str(file), "pr.diff"]), \
                        mock.patch.object(post_comments, "post") as post, redirect_stdout(io.StringIO()), \
                        self.assertRaises(SystemExit) as stopped:
                    post_comments.main()
                self.assertEqual(stopped.exception.code, 2)
                post.assert_not_called()


if __name__ == "__main__":
    unittest.main()
