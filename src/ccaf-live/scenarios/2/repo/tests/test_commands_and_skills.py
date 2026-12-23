"""S2.3: the team's command and skills are set up the way the page says."""

import unittest

from checks.commands_and_skills import find_commands, hidden_by_personal, may_use, prompt_for, who_starts
from demo.config_session import PRIYA, TOM


class CommandsTest(unittest.TestCase):
    def setUp(self):
        self.team = {c["name"]: c for c in find_commands(TOM)}

    def test_everyone_who_clones_gets_the_team_commands(self):
        self.assertEqual(sorted(self.team), ["map-legacy", "pr-check", "release"])

    def test_a_personal_copy_hides_the_team_skill_only_for_its_owner(self):
        self.assertEqual(hidden_by_personal(find_commands(PRIYA)), ["map-legacy"])
        self.assertEqual(hidden_by_personal(find_commands(TOM)), [])

    def test_only_you_can_start_a_release(self):
        self.assertEqual(who_starts(self.team["release"]), "you")

    def test_what_you_type_ends_up_in_the_prompt(self):
        self.assertIn("focus: src/api security", prompt_for(self.team["pr-check"], "src/api security"))

    def test_the_mapping_skill_is_forked_and_cannot_edit(self):
        skill = self.team["map-legacy"]
        self.assertEqual(skill["fields"]["context"], "fork")
        self.assertEqual(may_use(skill, "Edit(legacy/feed.js)"), "blocked")
        self.assertEqual(may_use(skill, "Bash(rm x)"), "normal permission rules")  # allowed-tools is not a limit

    def test_a_rule_with_a_star_covers_the_real_command(self):
        skill = self.team["map-legacy"]
        for call in ("Bash(git log --oneline legacy/feed.js)", "Bash(git log)"):
            self.assertEqual(may_use(skill, call), "runs without asking")
        self.assertEqual(may_use(skill, "Bash(git push)"), "normal permission rules")


if __name__ == "__main__":
    unittest.main()
