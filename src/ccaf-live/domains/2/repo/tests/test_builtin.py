"""Grep looks inside files and Glob at names, Edit never guesses, Write never loses a text that nobody read, and one
name is not all names.

Which tool Claude picks is scripted (demo/portal_jobs.py). What each call finds, refuses and changes is the code's part."""

import ast
import json
import sys
import unittest

from builtin.old_rules import ONE_SEARCH, READ_ALL
from builtin.portal_desk import LOOK, WORK, shortest_anchor, steps_right, work
from builtin.rules import JOB
from builtin.toolbox import TEST_COMMAND, TOOLS, Toolbox, fits
from builtin.working_copy import PORTAL, WorkingCopy, run_tests
from claude_env import ScriptedClient
from demo.portal_jobs import FLOW, HELPER, ISSUE, NEW_LINE, OLD_LINE, QUESTION, SLIP, USERS, WISH, scripted_claude
from descriptions.check import check_tools
from descriptions.lookups import call_tool, read_result
from roles.team import fitted

LETTERS = "portal/letters.py"
TWICE = """    lines.append(f"Deductible: {dollars(claim['deductible'])}")\n"""  # this line is in two letters
ABOVE = "    lines += amount_lines(claim)\n"


class Fresh(unittest.TestCase):
    def setUp(self):
        self.copy = WorkingCopy()
        self.box = Toolbox(self.copy, WORK)

    def use(self, name: str, **given) -> str:
        """A call that has to work."""
        result = self.box.call_tool(name, given)
        self.assertFalse(result["isError"], result)
        return result["content"][0]["text"]

    def refused(self, name: str, given) -> str:
        """A call that has to come back as an error, and may change nothing."""
        before = dict(self.copy.files)
        result = self.box.call_tool(name, given)
        self.assertTrue(result["isError"], (name, given))
        self.assertEqual(self.copy.files, before)
        return result["content"][0]["text"]


class SearchTest(Fresh):
    def test_grep_looks_inside_files_and_glob_only_at_names(self):
        self.assertEqual(self.use("Glob", pattern="**/*payout*"), "portal/payouts.py\ntests/test_payouts.py")
        steps = {file for _, file in FLOW}
        self.assertFalse(steps & set(self.use("Glob", pattern="**/*payout*").splitlines()))  # no step of the flow is among them
        self.assertEqual(self.use("Grep", pattern="def payout_letter"), LETTERS)
        self.assertEqual(self.use("Grep", pattern="def payout_letter", output_mode="content"), f"{LETTERS}:15:def payout_letter(claim, paid):")

    def test_a_search_can_leave_the_tests_out(self):
        everywhere = self.use("Grep", pattern=HELPER, output_mode="content").splitlines()
        program = self.use("Grep", pattern=HELPER, output_mode="content", path="portal").splitlines()
        self.assertEqual((len(everywhere), len(program)), (7, 4))
        self.assertEqual(self.use("Grep", pattern=HELPER, output_mode="content", glob="portal/*.py").splitlines(), program)
        self.assertEqual(self.use("Grep", pattern=HELPER, path="./portal/letters.py"), LETTERS)
        self.assertEqual(self.use("Grep", pattern="slip", glob="*.txt"), SLIP)

    def test_nothing_found_is_an_answer_and_a_wrong_question_is_an_error(self):
        self.assertEqual(self.use("Grep", pattern="calculate_fees"), "No matches found")
        self.assertEqual(self.use("Glob", pattern="*.js"), "No files found")
        self.refused("Grep", {"pattern": "def ("})
        self.refused("Grep", {"pattern": "def", "path": "portals"})
        self.refused("Read", {"file_path": "portal/letter.py"})

    def test_glob_patterns(self):
        for pattern, name, fit in (("*.py", LETTERS, False), ("**/*.py", LETTERS, True), ("**/*.py", "setup.py", True), ("portal/*", LETTERS, True),
                                   ("portal/**", "portal/a/b.py", True), ("portal/*.py", "portal/a/b.py", False), ("**/*.{py,txt}", SLIP, True),
                                   ("portal/l?gin.py", "portal/login.py", True), ("portal.*", "portal/login.py", False), ("", LETTERS, False)):
            self.assertEqual(fits(pattern, name), fit, (pattern, name))


class ChangeTest(Fresh):
    def test_edit_refuses_a_text_that_is_there_twice(self):
        self.assertIn("2 times", self.refused("Edit", {"file_path": LETTERS, "old_string": TWICE, "new_string": ""}))
        self.use("Edit", file_path=LETTERS, old_string=ABOVE + TWICE, new_string=ABOVE)
        self.assertEqual(self.copy.changes(), [f"{LETTERS} - {TWICE.strip()}"])

    def test_edit_refuses_what_it_can_not_place(self):
        self.copy.files["forms/line.txt"] = "- - -"
        for old, new in (("not in there", "x"), ("", "x"), (ABOVE, ABOVE), (ABOVE.strip() + " ", "x")):
            self.refused("Edit", {"file_path": LETTERS, "old_string": old, "new_string": new})
        self.assertIn("2 times", self.refused("Edit", {"file_path": "forms/line.txt", "old_string": "- -", "new_string": "="}))  # they overlap

    def test_replace_all_would_change_the_refusal_too(self):
        self.use("Edit", file_path=LETTERS, old_string=TWICE, new_string="", replace_all=True)
        passed, printed = self.copy.check()
        self.assertFalse(passed)
        self.assertIn("FAIL: test_refusal_letter_shows_loss_and_deductible", printed)

    def test_write_does_not_replace_a_file_that_nobody_has_read(self):
        self.assertIn("Read it first", self.refused("Write", {"file_path": SLIP, "content": "Office copy"}))
        self.use("Read", file_path=SLIP)
        self.use("Write", file_path=SLIP, content="Office copy\n")
        self.assertEqual(len(self.copy.changes()), 16)  # and it keeps nothing: 15 lines went out, 1 came in
        self.use("Write", file_path="forms/thanks.txt", content="Thank you.")  # a new file has nothing to lose

    def test_no_file_outside_the_project(self):
        for name in ("../x.py", "/etc/hosts", "portal/../../x.py", "C:\\x.py", "", ".", ".env", "portal", "portal/web.py/x.py", "a\0b", "x" * 300):
            self.refused("Write", {"file_path": name, "content": "x"})
            self.refused("Read", {"file_path": name})

    def test_wrong_input_is_an_error_and_never_a_crash(self):
        for name in WORK:
            for given in (None, [], {}, {"file_path": None}, {"pattern": 7}, {"command": ["ls"]}, {"file_path": LETTERS, "line": 15}):
                self.refused(name, given)
        self.refused("Edit", {"file_path": LETTERS, "old_string": TWICE, "new_string": "", "replace_all": "yes"})
        self.refused("Grep", {"pattern": "x", "output_mode": "lines"})
        self.refused("MultiEdit", {"file_path": LETTERS})
        self.assertEqual(self.use("Grep", pattern="def close", path=None), "portal/archive.py")  # null counts as left out

    def test_bash_runs_the_tests_and_nothing_else(self):
        for command in ("grep -rn amount_lines .", "cat portal/web.py", f"{TEST_COMMAND}; rm -r portal", "", f"{TEST_COMMAND} tests.test_letters"):
            self.assertIn("only", self.refused("Bash", {"command": command}))
        self.assertIn("test_payout_letter_shows_each_figure_once", self.refused("Bash", {"command": TEST_COMMAND}))  # issue #7 is open


class CopyTest(Fresh):
    def test_the_portal_itself_never_changes(self):
        self.use("Edit", file_path=LETTERS, old_string=ABOVE, new_string="")
        self.assertEqual((PORTAL / LETTERS).read_text(encoding="utf-8"), WorkingCopy().files[LETTERS])
        self.assertIn(ABOVE, WorkingCopy().files[LETTERS])

    def test_a_changed_test_proves_nothing(self):
        self.copy.files["tests/test_letters.py"] = "import unittest\n"
        self.assertTrue(run_tests(self.copy.files)[0])
        self.assertFalse(self.copy.check()[0])

    def test_code_that_does_not_load_and_no_tests_at_all_are_failures(self):
        self.copy.files[LETTERS] = "def payout_letter(:\n"
        self.assertFalse(self.copy.check()[0])
        self.assertFalse(run_tests({LETTERS: ""})[0])

    def test_a_run_of_the_portals_tests_leaves_nothing_behind(self):
        path = sys.path[:]
        self.copy.check()
        self.assertEqual((sys.path, "portal" in sys.modules, "tests.test_letters" in sys.modules), (path, False, False))

    def test_the_portal_knows_the_figures_of_the_backend(self):
        for claim_id in ("TC-118", "TC-125", "TC-127"):
            payable = read_result(call_tool("verify_claim_against_policy", {"claim_id": claim_id}))["payable"]
            code = self.copy.files["portal/records.py"], self.copy.files["portal/amounts.py"]
            names: dict = {}
            exec("\n".join(code), names)  # two files without an import
            self.assertEqual(names["net_amount"](names["open_claim"](claim_id)), payable)


class JobTest(unittest.TestCase):
    def setUp(self):
        self.client = ScriptedClient([scripted_claude] * 30)

    def test_following_the_calls_opens_a_quarter_of_the_files(self):
        everything = work(self.client, QUESTION, rules=READ_ALL, names=LOOK)
        followed = work(self.client, QUESTION, names=LOOK)
        self.assertEqual((len(everything.opened()), len(followed.opened())), (24, 6))
        self.assertLess(followed.characters() * 3, everything.characters())
        for job in (everything, followed):
            self.assertTrue(steps_right(job.run.answer, FLOW))

    def test_an_answer_with_a_wrong_order_or_file_is_not_right(self):
        lines = [f"{step} ({file})" for step, file in FLOW]
        self.assertTrue(steps_right("\n".join([*lines[:4], "greeting (portal/letters.py)", lines[4]]), FLOW))
        for answer in (lines[::-1], lines[:4], [lines[0].replace("records", "web"), *lines[1:]], []):
            self.assertFalse(steps_right("\n".join(answer), FLOW))

    def test_a_question_gets_no_tool_that_changes_something(self):
        job = work(self.client, QUESTION, names=LOOK)
        self.assertEqual({tool["name"] for tool in self.client.requests[0]["tools"]}, set(LOOK))
        self.assertTrue(Toolbox(job.copy, LOOK).call_tool("Write", {"file_path": "forms/x.txt", "content": "x"})["isError"])

    def test_one_search_misses_the_users_behind_the_other_names(self):
        job = work(self.client, ISSUE, rules=ONE_SEARCH)
        self.assertEqual(job.came_up(USERS), [LETTERS])
        passed, printed = job.copy.check()
        self.assertFalse(passed)
        self.assertNotIn("FAIL: test_payout_letter", printed)  # the issue looks solved
        for broken in ("test_reminder_shows_the_deductible", "test_statement_shows_the_deductible_of_every_claim"):
            self.assertIn(f"FAIL: {broken}", printed)

    def test_every_name_first_then_one_line_changes(self):
        job = work(self.client, ISSUE)
        self.assertEqual(job.came_up(USERS), USERS)
        self.assertEqual([call.result["isError"] for call in job.run.calls if call.name == "Edit"], [True, False])
        self.assertEqual(job.copy.changes(), [f"{LETTERS} - {TWICE.strip()}"])
        self.assertTrue(job.copy.check()[0])

    def test_read_and_write_change_one_of_three_equal_slips(self):
        job = work(self.client, WISH)
        self.assertEqual([call.name for call in job.run.calls], ["Edit", "Read", "Write"])
        self.assertEqual(job.copy.changes(), [f"{SLIP} - {OLD_LINE}", f"{SLIP} + {NEW_LINE}"])
        self.assertEqual(job.copy.files[SLIP].splitlines()[-1], NEW_LINE)

    def test_how_long_a_unique_text_has_to_be(self):
        files = WorkingCopy().files
        self.assertEqual(shortest_anchor(files[SLIP], 15), 11)
        self.assertEqual(shortest_anchor(files[LETTERS], files[LETTERS][:files[LETTERS].index(TWICE)].count("\n") + 1), 2)

    def test_the_labels_are_what_the_code_says(self):
        trees = {name: ast.parse(text) for name, text in WorkingCopy().files.items() if name.startswith("portal/") and name.endswith(".py")}
        defined = {node.name: name for name, tree in trees.items() for node in tree.body if isinstance(node, ast.FunctionDef)}
        entry = next(node for node in trees["portal/payouts.py"].body if getattr(node, "name", "") == "pay_claim")
        called = [line.value.func.id for line in entry.body if isinstance(getattr(line, "value", None), ast.Call)]
        self.assertEqual([(function, defined[function]) for function in called], FLOW)
        names = {HELPER, "money_block", "money_text"}
        # The files with a call, found by ast.walk(), of a function in names: by its plain name or as an attribute.
        users = set()
        for name, tree in trees.items():
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and (getattr(node.func, "id", None) or getattr(node.func, "attr", None)) in names:
                    users.add(name)
        self.assertEqual(sorted(users - {"portal/wording.py"}), USERS)  # wording.py only hands it on


class TextTest(unittest.TestCase):
    def test_the_six_descriptions_pass_the_check_of_task_1(self):
        for names in (WORK, LOOK):
            def run_example(name: str, given: dict) -> dict:
                copy = WorkingCopy()
                copy.files[LETTERS] = copy.files[LETTERS].replace(ABOVE + TWICE, ABOVE)  # with issue #7 solved, Bash has good news
                result = Toolbox(copy, names).call_tool(name, given)
                part = {"error" if result["isError"] else "text": result["content"][0]["text"]}
                return {"content": [{"type": "text", "text": json.dumps(part)}], "isError": result["isError"]}
            self.assertEqual(check_tools([fitted(tool, names) for tool in TOOLS if tool["name"] in names], run_example), [])

    def test_old_and_new_differ_in_the_rules_only(self):
        client = ScriptedClient([scripted_claude] * 30)
        work(client, QUESTION, rules=READ_ALL, names=LOOK)
        old = client.requests[-1]
        work(client, QUESTION, names=LOOK)
        self.assertEqual(old["tools"], client.requests[-1]["tools"])
        for request in (old, client.requests[-1]):
            self.assertTrue(request["system"].startswith(JOB))


if __name__ == "__main__":
    unittest.main()
