"""S2.3: the team's commands and skills are set up the way the page says, and typed words land where they should."""

import unittest

from checks.commands_and_skills import find_commands, hidden_by_personal, may_use, only_theirs, prompt_for, who_starts
from demo.config_session import PRIYA, TOM


def command(body: str, **fields) -> dict:
    return {"name": "try", "scope": "project", "kind": "command", "fields": fields, "body": body}


class CommandsTest(unittest.TestCase):
    def setUp(self):
        self.team = {c["name"]: c for c in find_commands(TOM)}

    def test_everyone_who_clones_gets_the_team_commands(self):
        self.assertEqual(sorted(self.team), ["api:endpoint", "changelog", "fix-issue", "map-legacy", "pr-check", "release"])

    def test_a_sub_folder_becomes_a_prefix(self):
        self.assertEqual(self.team["api:endpoint"]["kind"], "command")
        self.assertNotIn("endpoint", self.team)

    def test_a_personal_copy_hides_the_team_skill_only_for_its_owner(self):
        self.assertEqual(hidden_by_personal(find_commands(PRIYA)), ["map-legacy"])
        self.assertEqual(hidden_by_personal(find_commands(TOM)), [])

    def test_a_personal_command_reaches_only_its_owner(self):
        priya, tom = find_commands(PRIYA), find_commands(TOM)
        self.assertEqual(only_theirs(priya, tom), ["standup"])
        self.assertEqual(only_theirs(tom, priya), [])
        self.assertEqual([c["scope"] for c in priya if c["name"] == "standup"], ["personal"])

    def test_only_you_can_start_a_release_or_a_changelog(self):
        self.assertEqual(who_starts(self.team["release"]), "only you")
        self.assertEqual(who_starts(self.team["changelog"]), "only you")
        self.assertEqual(self.team["changelog"]["fields"]["model"], "haiku")
        self.assertEqual(who_starts(self.team["pr-check"]), "you or Claude")

    def test_what_you_type_ends_up_in_the_prompt(self):
        self.assertIn("focus: src/api security", prompt_for(self.team["pr-check"], "src/api security"))

    def test_positions_count_from_zero(self):
        text = prompt_for(self.team["fix-issue"], "412 high")
        self.assertIn("issue #412. Its priority is high.", text)
        self.assertIn("git switch -c fix-412", text)
        self.assertIn("priority is $1.", prompt_for(self.team["fix-issue"], "412"))  # no second word: $1 stays

    def test_longer_tokens_first_and_quotes_keep_words_together(self):
        body = "$10|$1|$0|$ARGUMENTS[1]|$HOME\n"
        self.assertEqual(prompt_for(command(body), "a b c d e f g h i j k"), "k|b|a|b|$HOME\n")
        self.assertEqual(prompt_for(command("$0/$1\n"), '"very high" 412'), "very high/412\n")

    def test_named_arguments_follow_the_order_and_a_missing_one_is_empty(self):
        endpoint = self.team["api:endpoint"]
        self.assertEqual(endpoint["fields"]["arguments"], ["method", "path"])
        self.assertTrue(prompt_for(endpoint, "GET /orders/{parcelId}").startswith("Add the endpoint GET /orders/{parcelId} to"))
        self.assertTrue(prompt_for(endpoint, "GET").startswith("Add the endpoint GET  to"))

    def test_words_with_no_placeholder_go_at_the_end(self):
        self.assertTrue(prompt_for(self.team["changelog"], "1.4.0").endswith("\nARGUMENTS: 1.4.0\n"))
        self.assertNotIn("ARGUMENTS: ", prompt_for(self.team["changelog"], ""))
        self.assertNotIn("ARGUMENTS: ", prompt_for(self.team["fix-issue"], "412 high"))

    def test_the_mapping_skill_is_forked_and_cannot_edit(self):
        skill = self.team["map-legacy"]
        self.assertEqual(skill["fields"]["context"], "fork")
        self.assertEqual(may_use(skill, "Edit(legacy/feed.js)"), "blocked")
        self.assertEqual(may_use(skill, "Bash(rm x)"), "normal permission rules")  # Bash isn't locked

    def test_allowed_tools_with_a_star_only_skips_the_question(self):
        fix = self.team["fix-issue"]
        for call in ("Bash(git switch -c fix-412)", "Bash(git switch -c fix-7 --no-track)"):
            self.assertEqual(may_use(fix, call), "runs without asking")
        for call in ("Bash(git switch main)", "Bash(git push)", "Edit(src/api/orders.ts)"):
            self.assertEqual(may_use(fix, call), "normal permission rules")  # allowed-tools is not a limit


if __name__ == "__main__":
    unittest.main()
