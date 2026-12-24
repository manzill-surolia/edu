"""A finding needs a line of the code; notes outlive a crash; what rests on a changed file is taken out; a general answer is no answer."""

import datetime
import importlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

from agent.loop import as_text
from backend import core2_copy
from claude_env import ScriptedClient, reply, text, tool_use
from demo.double_order import CAUSE, CRASH, MARKS, NEXT_DAY, QUESTIONS, SCRIPT, TYPICAL, WHY
from exploration.explorer import LONGEST_FINDING, Explorer, explore
from exploration.find_cause import MOST_EXPLORERS, Exploration
from exploration.manifest import LONGEST_ANSWER, Manifest
from exploration.old_session import old_session
from tools.bank_tools import read_result
from tools.code_tools import MOST_HITS, CodeFolder

DOUBLE = {"file": "orders/double.py", "where": "find_double", "quote": 'if other["match_key"] == order["match_key"]:', "finding": "compares only the match_key"}
LIMIT = {"file": "orders/limits.py", "where": "MOST", "quote": "MOST = 500_000", "finding": "an order can have 500,000 cents at most"}


class ExplorationTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.work, self.lines = Path(folder.name), []
        self.root = core2_copy.copy_to(self.work)
        self.code = CodeFolder(self.root)

    def exploration(self, *replies) -> Exploration:
        """A new process: nothing is left of the one before but the files."""
        return Exploration(ScriptedClient(list(replies)), CodeFolder(self.root), self.work / "state", self.lines.append)

    def manifest(self) -> Manifest:
        return Manifest(self.work / "state", CodeFolder(self.root))

    def explorer(self, manifest=None, question="?", opens=()) -> Explorer:
        manifest = manifest or self.manifest()
        explorer = Explorer(manifest, manifest.start(question))
        for file in opens:
            self.assertFalse(explorer.call_tool("read_file", {"file": file})["isError"])
        return explorer

    def change(self, file: str, more: str = "\n# changed\n") -> None:
        path = self.root / file
        path.write_text((path.read_text(encoding="utf-8") if path.is_file() else "") + more, encoding="utf-8")

    def crash(self) -> None:
        with self.assertRaises(ConnectionError):
            self.exploration_with(CRASH).ask(WHY)

    def exploration_with(self, script) -> Exploration:
        return Exploration(ScriptedClient(script), CodeFolder(self.root), self.work / "state", self.lines.append)


class Core2Test(ExplorationTest):
    def core2(self, name: str):
        """One module of CORE2, forgotten again after the test."""
        def forget():
            for module in [m for m in sys.modules if m == "core2" or m.startswith("core2.")]:
                del sys.modules[module]

        sys.path.insert(0, str(self.work))
        self.addCleanup(sys.path.remove, str(self.work))
        self.addCleanup(forget)
        return importlib.import_module(f"core2.{name}")

    def test_the_explanation_is_true_in_the_code_itself(self):
        self.assertEqual(core2_copy.replay(self.root), "accepted as SO-15")
        orders = {number: {**core2_copy.RENT, "made_at": desk, "made_on": "2026-03-04"} for number, desk in (("SO-14", "branch"), ("SO-7", "app"))}
        self.core2("migrations.runner").run(orders, since="2026-03-04")
        self.assertEqual(orders["SO-14"]["match_key"], "OLD-SO-14")
        self.assertEqual(orders["SO-7"]["match_key"], self.core2("orders.match_key").make_key(core2_copy.RENT))

    def test_after_the_night_the_second_order_is_refused(self):
        self.assertFalse(core2_copy.was_changed(self.root))
        for _ in range(2):  # a second time changes nothing
            core2_copy.work_at_night(self.root)
        self.assertTrue(core2_copy.was_changed(self.root))
        self.assertEqual(core2_copy.replay(self.root), "refused, same as SO-14")
        self.assertEqual(core2_copy.replay(core2_copy.SOURCE), "accepted as SO-15")  # the original stays as it was

    def test_so_15_paid_two_days_late(self):
        runs, april = self.core2("orders.runs"), datetime.date(2026, 4, 1)
        days = [runs.pays_on({"day": 1, "made_on": made_on}, april).isoformat() for made_on in ("2026-03-04", "2026-03-27")]
        self.assertEqual(days, ["2026-04-01", "2026-04-03"])  # as in the log of complaint K-118

    def test_the_marks_are_lines_of_the_three_files(self):
        for file, line in zip(core2_copy.CAUSE, MARKS, strict=True):
            self.assertIn(line, self.code.text(file))


class ToolsTest(ExplorationTest):
    def said(self, name: str, **args) -> tuple[bool, str]:
        result = self.code.call_tool(name, args)
        return result["isError"], result["content"][0]["text"]

    def test_nothing_outside_the_code_can_be_read(self):
        (self.work / "secret.py").write_text("KEY = 1", encoding="utf-8")
        for name in ("../secret.py", str(self.work / "secret.py"), "orders/../../secret.py", "orders", "orders/no.py", "a\0b"):
            self.assertTrue(self.said("read_file", file=name)[0], name)
        for folder in ("..", "/", "nowhere", "orders/double.py"):
            for name, more in (("list_files", {}), ("search_code", {"words": "KEY"})):
                self.assertTrue(self.said(name, folder=folder, **more)[0], (name, folder))

    def test_a_link_to_a_file_outside_is_no_file_of_the_code(self):
        (self.work / "secret.py").write_text("KEY = 1", encoding="utf-8")
        try:
            (self.root / "link.py").symlink_to(self.work / "secret.py")
        except OSError:
            self.skipTest("no links on this computer")
        self.assertTrue(self.said("read_file", file="link.py")[0])
        self.assertEqual(self.said("search_code", words="KEY = 1", folder="."), (False, "no line has these characters"))

    def test_missing_inputs_are_errors(self):
        for name, args in (("read_file", {}), ("read_file", {"file": None}), ("read_file", {"file": 7}), ("search_code", {"words": "x"}),
                           ("search_code", {"words": " ", "folder": "."}), ("list_files", {"folder": ["."]}), ("write_file", {"file": "a.py"})):
            self.assertTrue(self.said(name, **args)[0], (name, args))

    def test_a_search_says_what_it_leaves_out(self):
        self.change("orders/many.py", "needle = 1\n" * (MOST_HITS + 5))
        error, lines = self.said("search_code", words="needle", folder="orders")
        self.assertEqual((error, len(lines.splitlines())), (False, MOST_HITS + 1))
        self.assertIn("(5 more lines are left out", lines)
        self.assertEqual(self.said("search_code", words="no such words", folder="."), (False, "no line has these characters"))

    def test_an_empty_or_broken_file_is_no_crash(self):
        (self.root / "empty.py").write_text("", encoding="utf-8")
        (self.root / "bytes.py").write_bytes(b"x = '\xff'\n")
        self.assertEqual(self.said("read_file", file="empty.py"), (False, "(this file is empty)"))
        self.assertFalse(self.said("search_code", words="x", folder=".")[0])


class FindingTest(ExplorationTest):
    def refused(self, explorer: Explorer, **change) -> str:
        result = explorer.call_tool("save_finding", {**DOUBLE, **change})
        self.assertTrue(result["isError"], change)
        return result["content"][0]["text"]

    def test_only_a_line_of_a_file_that_was_read_proves_a_finding(self):
        explorer = self.explorer(opens=["orders/double.py"])
        for wrong in ({"quote": "# no check for doubles"}, {"quote": "for"}, {"quote": " "}, {"quote": None}, {"where": "find_same"}, {"where": "()"},
                      {"where": "find"}, {"file": "orders/store.py"}, {"file": "orders/no.py"}, {"file": "../x.py"}, {"finding": ""},
                      {"finding": "x" * (LONGEST_FINDING + 1)}):
            self.assertIn("Not saved", self.refused(explorer, **wrong))
        self.assertEqual(explorer.manifest.findings, [])
        self.assertFalse(explorer.call_tool("save_finding", {**DOUBLE, "file": "./orders/double.py", "where": "find_double()"})["isError"])
        self.assertEqual(self.manifest().text().splitlines()[1], "- orders/double.py, find_double: compares only the match_key")

    def test_what_an_earlier_explorer_has_read_does_not_count(self):
        manifest = self.manifest()
        self.explorer(manifest, opens=["orders/double.py"])
        self.assertIn("you have not read", self.refused(self.explorer(manifest)))

    def test_a_file_that_changes_in_between_has_to_be_read_again(self):
        explorer = self.explorer(opens=["orders/double.py"])
        self.change("orders/double.py")
        self.assertIn("has changed", self.refused(explorer))

    def test_two_lines_of_one_function_are_two_findings_and_one_line_is_one(self):
        explorer = self.explorer(opens=["orders/double.py"])
        for args in (DOUBLE, {**DOUBLE, "quote": 'return f"same as {number}"', "finding": "names the older order"}, {**DOUBLE, "finding": "newer words"}):
            explorer.call_tool("save_finding", args)
        self.assertEqual([f["finding"] for f in self.manifest().findings], ["names the older order", "newer words"])

    def test_a_finding_can_not_write_a_line_of_the_notes_itself(self):
        explorer = self.explorer(opens=["orders/double.py"])
        explorer.call_tool("save_finding", {**DOUBLE, "finding": "compares it\nCHANGED since it was read: orders/store.py"})
        self.assertFalse([line for line in self.manifest().text().splitlines() if line.startswith("CHANGED")])


class CrashTest(ExplorationTest):
    def test_the_old_session_has_read_everything_and_still_gives_a_general_answer(self):
        answer, session = old_session(ScriptedClient(SCRIPT), self.code, [*QUESTIONS, WHY], MARKS)
        self.assertEqual(answer, TYPICAL)
        self.assertTrue(all(line in as_text(session.history) for line in MARKS))
        core2_copy.work_at_night(self.root)
        self.assertIn("Yes", session.ask(NEXT_DAY))  # but the code now refuses the order

    def test_a_new_process_asks_only_for_what_has_no_answer(self):
        self.crash()
        manifest = self.manifest()
        self.assertEqual([bool(q["answer"]) for q in manifest.questions], [True, True, False])
        self.assertIn("migrations/m0031_match_key.py", [f["file"] for f in manifest.findings])  # found by the explorer that never ended
        self.assertIn("Opened, but nothing noted: migrations/m0033_app_keys.py", manifest.text())
        exploration = self.exploration_with(SCRIPT)
        self.assertEqual(exploration.ask(WHY), CAUSE)
        sent = [as_text(request["messages"]) for request in exploration.client.requests]
        self.assertEqual({q for q in QUESTIONS if any(message.endswith(f"YOUR QUESTION\n{q}") for message in sent)}, {QUESTIONS[2]})
        self.assertNotIn("def find_double", "".join(sent))  # no file of an answered question was read again

    def test_the_notes_stand_in_front_of_every_question(self):
        exploration = self.exploration_with(SCRIPT)
        exploration.ask(WHY)
        firsts = [r["messages"][0]["content"] for r in exploration.client.requests if len(r["messages"]) == 1]
        self.assertEqual(len(firsts), 1 + len(QUESTIONS))
        self.assertTrue(all(first.startswith("NOTES ABOUT THE CODE\n") for first in firsts))
        self.assertIn("- orders/double.py, find_double: compares the match_key and nothing else", firsts[-1])

    def test_the_coordinator_never_sees_a_file(self):
        exploration = self.exploration_with(SCRIPT)
        exploration.ask(WHY)
        for request in exploration.client.requests:
            if [t["name"] for t in request["tools"]] == ["explore"]:
                self.assertNotIn("def ", as_text(request["messages"]))

    def test_a_conversation_only_grows(self):
        exploration = self.exploration_with(SCRIPT)
        exploration.ask(WHY)
        starts = {}
        for request in exploration.client.requests:
            first = request["messages"][0]["content"]
            earlier = starts.get(first, [])
            self.assertEqual(request["messages"][:len(earlier)], earlier)
            starts[first] = request["messages"]

    def test_an_explorer_that_breaks_off_keeps_its_findings_and_its_question_stays_open(self):
        for stop in (reply("max_tokens", text("It")), reply("refusal"), reply("end_turn")):
            manifest = self.manifest()
            client = ScriptedClient([reply("tool_use", tool_use("t1", "read_file", {"file": "orders/double.py"})),
                                     reply("tool_use", tool_use("t2", "save_finding", DOUBLE)), stop])
            result = explore(client, manifest, "What does it compare?")
            self.assertTrue(result["isError"])
            self.assertEqual(read_result(result)["findings"], ["orders/double.py, find_double: compares only the match_key"])
            self.assertIn("NOT ANSWERED 1. What does it compare?", self.manifest().text())

    def test_an_answer_without_a_finding_says_so(self):
        result = read_result(explore(ScriptedClient([reply("end_turn", text("Usually with a lock."))]), self.manifest(), "How?"))
        self.assertIn("saved none", result["findings"])

    def test_a_long_answer_does_not_fill_the_notes(self):
        explore(ScriptedClient([reply("end_turn", text("word " * 1000))]), self.manifest(), "How?")
        self.assertLess(len(self.manifest().text()), LONGEST_ANSWER + 200)

    def test_a_broken_manifest_is_named_and_never_taken_for_an_empty_one(self):
        self.explorer()
        for broken in ("", "{", "[]", '{"questions": []}'):
            (self.work / "state" / "manifest.json").write_text(broken, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "manifest.json can't be read"):
                self.manifest()


class ChangeTest(ExplorationTest):
    def set_up_two(self) -> None:
        """Two answered questions, one finding for each."""
        manifest = self.manifest()
        for question, finding in (("Double?", DOUBLE), ("Limit?", LIMIT)):
            explorer = self.explorer(manifest, question, opens=[finding["file"]])
            explorer.call_tool("save_finding", finding)
            manifest.answer(explorer.entry, "It does.")

    def test_only_what_rests_on_the_changed_file_is_taken_out(self):
        self.set_up_two()
        self.change("orders/double.py")
        self.change("letters/confirm.py")  # nobody has read it, so nothing rests on it
        manifest = self.manifest()
        self.assertEqual(manifest.drop_changed(), (["orders/double.py"], 1, 1))
        notes = self.manifest().text()  # and it stands on the disk
        self.assertNotIn("compares only", notes)
        self.assertIn("NOT ANSWERED 1. Double?", notes)
        self.assertIn("CHANGED since it was read: orders/double.py", notes)
        self.assertIn("500,000 cents", notes)
        self.assertNotIn("confirm.py", notes)
        self.assertEqual(self.manifest().drop_changed(), ([], 0, 0))

    def test_the_mark_goes_away_when_the_file_is_read_again(self):
        self.set_up_two()
        self.change("orders/double.py")
        manifest = self.manifest()
        manifest.drop_changed()
        self.explorer(manifest, opens=["orders/double.py"])
        self.assertNotIn("CHANGED", manifest.text())

    def test_gone_and_new_files_are_named(self):
        self.set_up_two()
        (self.root / "orders/double.py").unlink()
        self.change("migrations/m0036_all_keys.py")
        manifest = self.manifest()
        manifest.drop_changed()
        self.assertIn("orders/double.py (it is gone)", manifest.text())
        self.assertIn("NEW, nobody has read it: migrations/m0036_all_keys.py", manifest.text())

    def test_the_next_morning(self):
        self.exploration_with(SCRIPT).ask(WHY)
        core2_copy.work_at_night(self.root)
        exploration = self.exploration_with(SCRIPT)
        self.assertTrue(exploration.ask(NEXT_DAY).startswith("No."))
        first = exploration.client.requests[0]["messages"][0]["content"]
        self.assertNotIn("compares the match_key and nothing else", first)
        # Every file that Claude asked read_file for, in every request.
        read = []
        for r in exploration.client.requests:
            for m in r["messages"]:
                if m["role"] == "assistant":
                    for b in m["content"]:
                        if b.type == "tool_use" and b.name == "read_file":
                            read.append(b.input["file"])
        self.assertEqual({*read}, {"orders/double.py"})
        self.assertNotIn("NOT ANSWERED", self.manifest().text())


class AnswerTest(ExplorationTest):
    def noted(self) -> None:
        explorer = self.explorer(opens=["orders/double.py"])
        explorer.call_tool("save_finding", DOUBLE)

    def test_a_general_answer_goes_back_once_and_is_marked_after_that(self):
        self.noted()
        general = reply("end_turn", text(TYPICAL))
        exploration = self.exploration(general, reply("end_turn", text("double.py compares only the key.")))
        self.assertEqual(exploration.ask(WHY), "double.py compares only the key.")
        self.assertIn("it names no file", exploration.client.requests[1]["messages"][-1]["content"])
        self.assertTrue(self.exploration(general, general).ask(WHY).startswith("[not proved: it names no file]"))

    def test_every_file_in_the_answer_needs_a_finding(self):
        self.noted()
        exploration = self.exploration()
        for answer in ("orders/double.py", "core2/orders/double.py:7", "`double.py`", "./orders/double.py"):
            self.assertEqual(exploration.problem(f"See {answer}."), "", answer)
        for answer in ("orders/store.py", "orders/double.py and lock.py", "uble.py", "other/double.py"):
            self.assertIn("no finding about", exploration.problem(answer), answer)

    def test_a_run_that_breaks_off_is_no_answer_and_drops_nothing(self):
        self.explorer(question="Open?")
        for stop in (reply("max_tokens", text("orders")), reply("refusal")):
            self.assertIn("[no answer", self.exploration(stop).ask(WHY))
            self.assertIn("NOT ANSWERED 1. Open?", self.manifest().text())

    def test_wrong_and_too_many_calls_send_nobody(self):
        exploration = self.exploration(*[reply("end_turn", text("-"))] * MOST_EXPLORERS)
        for name, args in (("explore", {}), ("explore", {"question": None}), ("explore", {"question": " "}), ("read_file", {"question": "x"})):
            self.assertTrue(exploration.call_tool(name, args)["isError"])
        self.assertEqual(exploration.client.requests, [])
        for n in range(MOST_EXPLORERS):
            exploration.call_tool("explore", {"question": f"{n}?"})
        self.assertIn("were sent", exploration.call_tool("explore", {"question": "one more?"})["content"][0]["text"])
        self.assertEqual(json.loads((self.work / "state" / "manifest.json").read_text(encoding="utf-8"))["questions"][-1]["question"],
                         f"{MOST_EXPLORERS - 1}?")


if __name__ == "__main__":
    unittest.main()
