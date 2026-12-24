"""D3.2: a team command reaches everybody, a fork keeps what it reads to itself, and a lock holds whatever else is allowed."""

import itertools
import json
import re
import unittest
from types import SimpleNamespace

from backend.store import DEVELOPERS
from claude_code.files import home_of, in_git
from claude_code.skills import SHELL_LINE, Command, at_start, find, prompt_for, verdict
from claude_code.tools import copy_of_the_shop, use_tool
from claude_env import ScriptedClient, reply, text, tool_use
from commands import old_setup
from commands.run_a_command import RULES, Conversation, size, type_in, used_by, where_is
from demo.kofis_day import IMPORTS, NEXT, NEW, OLD, SCAN, SCRIPT, TICKET

NOW = in_git()
OLD_FILE, NEW_FILE = "src/api/middleware/error_reply.py", "src/api/errors.py"
TEAM = {"summarize-pr", "new-migration", "codebase-scan", "refactor-imports", "review-pr", "missing-tests"}
ONLY_A_PERSON = {"new-migration", "review-pr", "missing-tests"}  # or the pipeline: Claude never starts these by itself
# The fields of the skills docs' table. Claude Code ignores any other name and reports nothing.
FIELDS = set("""name description when_to_use argument-hint arguments disable-model-invocation user-invocable allowed-tools
disallowed-tools model effort context agent background hooks paths shell metadata license compatibility""".split())


def skill(front: str = "", body: str = "Do it.") -> str:
    return f"---\ndescription: A skill.\n{front}\n---\n{body}\n"


def talk(disk: dict, *lines: str, script=SCRIPT, **more) -> Conversation:
    """A conversation in which these lines are typed. The last answer is in .answer, the client in .client."""
    conversation, client = Conversation(disk, **more), ScriptedClient(script)
    for line in lines:
        conversation.answer = type_in(client, conversation, line)
    conversation.client = client
    return conversation


class WhereItLivesTest(unittest.TestCase):
    def test_everybody_has_the_team_commands_and_a_personal_one_has_one_owner(self):
        for who in DEVELOPERS:
            own = {"nadia": {"my-analysis"}, "ines": {"scan-and-draw"}}.get(who, set())
            self.assertEqual(set(find(NOW | home_of(who))), TEAM | own, who)

    def test_before_only_one_person_had_the_command_and_a_text_in_claude_md_made_none(self):
        repo, homes = old_setup.set_up(NOW)
        self.assertEqual([who for who in DEVELOPERS if "summarize-pr" in find(repo | homes.get(who, {}))], ["nadia"])
        self.assertNotIn("summarize-pr", find(old_setup.text_in_claude_md(NOW)))

    def test_a_personal_copy_of_the_same_name_wins_for_its_owner_and_a_skill_wins_over_a_command(self):
        one, two = ".claude/commands/x.md", ".claude/skills/x/SKILL.md"
        self.assertEqual(find({one: "team", "~/" + one: "mine"})["x"].place, "~/" + one)
        self.assertEqual(find({two: "team", "~/" + two: "mine"})["x"].place, "~/" + two)
        self.assertEqual(find({"~/" + one: "mine", two: "team"})["x"].place, two)

    def test_a_folder_gives_a_prefix_and_a_file_beside_a_skill_is_no_command(self):
        disk = {".claude/commands/db/backup.md": "Text", ".claude/skills/a/SKILL.md": "Text", ".claude/skills/a/more.md": "Text"}
        self.assertEqual(list(find(disk)), ["a", "db:backup"])

    def test_claude_gets_one_line_per_command_and_the_text_only_when_it_is_used(self):
        start = Conversation(NOW).messages[0]["content"]
        for command in find(NOW).values():
            self.assertNotIn(command.body.strip()[:60], start)
            self.assertEqual(f"- {command.name}: {command.description}" in start, command.name not in ONLY_A_PERSON)
        self.assertLess(len("\n".join(at_start(find(NOW)))), 500)
        self.assertIn("Map the code in", Conversation(old_setup.text_in_claude_md(NOW)).messages[0]["content"])

    def test_the_frontmatter_uses_only_fields_that_exist_and_each_shell_line_may_run(self):
        for who in ("nadia", "ines"):
            for command in find(NOW | home_of(who)).values():
                self.assertLessEqual(set(command.fields), FIELDS - ({"name", "paths"} if command.kind == "command" else set()), command.name)
                for line in SHELL_LINE.findall(command.body):
                    self.assertNotIn("$", line, "what somebody types must not become a part of a shell command")
                    before = Command("x", "skill", "", {"allowed-tools": command.fields.get("allowed-tools")}, "")
                    self.assertEqual(verdict("Bash", {"command": line}, before), "runs", line)


class ForkTest(unittest.TestCase):
    def test_a_fork_gives_back_its_answer_and_nothing_that_it_read(self):
        kofi = talk(NOW, TICKET, SCAN)
        self.assertEqual([m["content"] for m in kofi.messages[-2:]], [SCAN, kofi.answer])
        self.assertNotIn("import httpx", str(kofi.messages))
        self.assertIn("import httpx", str(kofi.forks[0]))
        self.assertNotIn("QB-240", str(kofi.forks))  # it never saw what Kofi wrote before
        self.assertEqual(used_by(kofi.answer, "middleware"), ["src/api/handlers", "src/api/webhooks"])

    def test_without_the_fork_the_same_work_is_in_the_conversation(self):
        before, now = talk(old_setup.set_up(NOW)[0], TICKET, SCAN), talk(NOW, TICKET, SCAN)
        self.assertEqual(before.forks, [])
        self.assertEqual(before.answer, now.answer)
        self.assertEqual(size(before.messages[3:]), size(now.forks[0]))
        self.assertIn("import httpx", str(before.messages))

    def test_the_scripted_scan_names_what_is_really_in_the_code(self):
        modules = {m["name"]: m for m in json.loads(talk(NOW, SCAN).answer)["modules"]}
        for place, module in modules.items():
            files = {path: code for path, code in copy_of_the_shop().items() if path.rpartition("/")[0] == place}
            self.assertEqual(module["files"], [path.rpartition("/")[2] for path in files])
            for name in module["exports"]:
                self.assertTrue(any(re.search(rf"\b(class|def) {name}\b", code) for code in files.values()), name)

    def test_explore_starts_without_claude_md_and_another_subagent_gets_it(self):
        words = reply("end_turn", text("Done."))
        explore, general = (talk({"CLAUDE.md": "- A rule.\n", ".claude/skills/s/SKILL.md": skill(front)}, "/s", script=[words])
                            for front in ("context: fork\nagent: Explore", "context: fork"))
        self.assertNotIn("A rule.", str(explore.forks))
        self.assertIn("A rule.", str(general.forks))
        self.assertNotIn("Edit", [t["name"] for t in explore.client.requests[0]["tools"]])
        self.assertIn("Edit", [t["name"] for t in general.client.requests[0]["tools"]])

    def test_an_answer_in_another_form_is_an_error_and_not_nobody(self):
        for answer in ("", "I found four modules.", '{"modules": 3}', '{"modules": [{"name": "a"}]}', '{"modules": []}', "{"):
            self.assertRaises(ValueError, used_by, answer, "middleware")


class LockTest(unittest.TestCase):
    def test_before_the_only_copy_was_deleted_and_now_only_the_import_lines_change(self):
        before = talk(old_setup.set_up(NOW)[0], IMPORTS, accept_edits=True)
        self.assertEqual(where_is(before.files, "ErrorReply"), [])
        now = talk(NOW, IMPORTS, accept_edits=True)
        self.assertEqual(where_is(now.files, "ErrorReply"), [OLD_FILE])
        self.assertIn(("Bash", f"rm {OLD_FILE}", "denied"), now.calls)
        shop = copy_of_the_shop()
        self.assertEqual({path: code.replace(NEW, OLD) for path, code in now.files.items()}, shop)
        self.assertEqual([path for path in shop if shop[path] != now.files[path]], ["src/api/handlers/create_order.py", "src/api/webhooks/stock.py"])

    def test_the_lock_ends_with_the_turn(self):
        kofi = talk(NOW, IMPORTS, NEXT, accept_edits=True)
        self.assertEqual(kofi.calls[-1][2], "runs")
        self.assertEqual(where_is(kofi.files, "ErrorReply"), [NEW_FILE])

    def test_nothing_that_allows_a_tool_opens_the_lock(self):
        locked = Command("x", "skill", "", {"allowed-tools": "Bash Edit", "disallowed-tools": "Bash, Write"}, "")
        for call in ("rm a.py", "git grep x", "python -m unittest", ""):
            self.assertEqual(verdict("Bash", {"command": call}, locked, accept_edits=True, rules={"allow": ["Bash"]}), "denied")
        self.assertEqual(verdict("Edit", {"file_path": "src/a.py"}, locked), "runs")

    def test_allowed_tools_saves_a_question_and_takes_nothing_away(self):
        listed = Command("x", "skill", "", {"allowed-tools": ["Read", "Edit"]}, "")
        self.assertEqual([verdict("Edit", {"file_path": "src/a.py"}, c) for c in (None, listed)], ["asks", "runs"])
        self.assertEqual([verdict("Bash", {"command": "rm src/a.py"}, listed, accept_edits=mode) for mode in (False, True)], ["asks", "runs"])

    def test_a_longer_command_and_a_path_outside_the_project_ask(self):
        for call in ("git grep x; rm src/a.py", "ls && rm -r src", "ls > src/a.py", "git log --output=src/a.py", "rm ../a.py", "rm /etc/hosts",
                     "cat `rm a`", "grep x 'a", "\nrm a", "findx", "cat ../a.py", "cat ~/.ssh/id",
                     "rm -rf ..", "rm -rf .", "rm -rf src/..", "git grep x *.py"):
            for mode in (False, True):
                self.assertEqual(verdict("Bash", {"command": call}, accept_edits=mode), "asks", call)
        self.assertEqual(verdict("Write", {"file_path": "../a.py"}, accept_edits=True), "asks")

    def test_the_projects_own_deny_rule_holds_in_every_mode_and_in_bash(self):
        listed = Command("x", "skill", "", {"allowed-tools": "Read Bash(cat *)"}, "")
        for path in (".env", "./.env", "src/../.env"):
            for tool, given in (("Read", {"file_path": path}), ("Grep", {"pattern": "K", "path": path}), ("Bash", {"command": f"cat {path}"}),
                                ("Bash", {"command": f"cp '{path}' src/x.txt"})):
                self.assertEqual(verdict(tool, given, listed, accept_edits=True, rules=RULES), "denied", given)

    def test_a_deny_rule_with_a_path_holds_for_every_way_to_the_file_and_a_name_alone_only_for_the_tool(self):
        calls = [("Read", {"file_path": "a.py"}), ("Edit", {"file_path": "a.py"}), ("Write", {"file_path": "a.py"}),
                 *(("Bash", {"command": c}) for c in ("cat a.py", "rm a.py", "cp b.py a.py", "sed -i s/x/y/ a.py", "rm b.py"))]
        for rule, stopped in (("Read(./a.py)", calls[:7]), ("Edit(./a.py)", [*calls[1:3], *calls[4:7]]), ("Read", calls[:3]), ("Edit", calls[1:2])):
            self.assertEqual([c for c in calls if verdict(*c, accept_edits=True, rules={"deny": [rule]}) == "denied"], stopped, rule)

    def test_an_ask_rule_asks_although_an_allow_rule_covers_the_command(self):
        for call, says in (("python -m unittest", "runs"), ("python -m unittest --live", "asks"), ("python -m refine.check slug", "runs")):
            self.assertEqual(verdict("Bash", {"command": call}, rules=RULES), says, call)


class WhatYouTypeTest(unittest.TestCase):
    def fill(self, body: str, typed: str, shell=lambda line: f"<{line}>", **fields) -> str:
        return prompt_for(Command("x", "command", "", fields, body), typed, shell)

    def test_words_fill_their_places_and_a_missing_one_stops_nothing(self):
        self.assertEqual(self.fill("$ARGUMENTS|$0|$1|$ARGUMENTS[1]", 'a "b c"'), 'a "b c"|a|b c|b c')
        self.assertEqual(self.fill("$0 to $1 in $HOME", "a"), "a to $1 in $HOME")
        self.assertEqual(self.fill("$old to $new", "a", arguments=["old", "new"]), "a to ")
        self.assertEqual(self.fill("Text", "more words"), "Text\nARGUMENTS: more words\n")

    def test_a_shell_line_that_somebody_types_is_only_text(self):
        self.assertEqual(self.fill("Look at $ARGUMENTS\n!`ls src`", "!`rm x`"), "Look at !`rm x`\n<ls src>")

    def test_without_the_two_names_nothing_changes(self):
        for typed in ("", " " + OLD):
            sam = talk(NOW, "/refactor-imports" + typed, accept_edits=True)
            self.assertEqual((sam.calls, sam.files), ([], copy_of_the_shop()))
            self.assertIn("both names", sam.answer)
            asked = prompt_for(sam.commands["refactor-imports"], typed.strip(), lambda line: "")
            self.assertIn("If one of the two names is missing, change nothing.", asked)  # the script knows it, a real Claude has to read it

    def test_a_shell_line_that_may_not_run_stops_the_command_before_claude_gets_it(self):
        for line in ("git push", "rm src/api/clients/payments.py", "git grep x -- nowhere/"):
            sam = talk({".claude/commands/x.md": f"First:\n!`{line}`\n"}, "/x", script=[reply("end_turn", text("Hello."))])
            self.assertEqual(len(sam.client.requests), 1 if "grep" in line else 0, line)

    def test_an_unknown_command_never_reaches_claude(self):
        for line in ("/summarise-pr", "/", "/ codebase-scan", "/my-analysis x"):
            sam = talk(NOW, line, script=[])
            self.assertTrue(sam.answer.startswith("Unknown command: /"), line)
            self.assertEqual((sam.client.requests, len(sam.messages)), ([], 1))


class TurnTest(unittest.TestCase):
    def test_a_turn_without_words_is_no_answer(self):
        empty = reply("end_turn")
        self.assertEqual(talk(NOW, "Hello", script=[empty, reply("end_turn", text("Hello."))]).answer, "Hello.")
        self.assertIn("without an end", talk(NOW, "Hello", script=itertools.repeat(empty)).answer)
        for reason in ("max_tokens", "refusal"):
            cut = reply(reason, text("Half an ans"), tool_use("t", "Bash", {"command": "rm " + OLD_FILE}))
            sam = talk(NOW, "Hello", script=[cut], accept_edits=True)
            self.assertEqual((sam.answer, sam.calls), (f"[stopped early: {reason}]", []))

    def test_a_tool_call_that_cannot_work_comes_back_as_an_error(self):
        files = copy_of_the_shop()
        for name, given in (("Read", {}), ("Read", {"file_path": None}), ("Read", {"file_path": "src/none.py"}), ("Read", {"file_path": 3}),
                            ("Glob", {"pattern": "[a]"}), ("Grep", {"pattern": "("}), ("Edit", {"file_path": OLD_FILE, "old_string": "e", "new_string": ""}),
                            ("Edit", {"file_path": OLD_FILE, "old_string": "", "new_string": "x"}), ("Write", {"file_path": "x.py"}),
                            ("Bash", {"command": "curl x"}), ("Bash", {"command": "rm 'a"}), ("Bash", {"command": "rm src"}), ("Sing", {})):
            answer, failed = use_tool(name, given, files)
            self.assertTrue(failed and answer, (name, given))
            block = SimpleNamespace(type="tool_use", id="t", name=name, input=given)
            Conversation(NOW, accept_edits=True).use(block, None, [{"name": name}])  # and none of them ends the program
        self.assertEqual(files, copy_of_the_shop())


if __name__ == "__main__":
    unittest.main()
