"""E2.4: the team's server and a personal one in one session, and no secret in the shared file."""

import unittest

from checks.server_scopes import literal_secrets, load, servers_for
from checks.team import HOMES, PROJECT
from demo.environments import ENVIRONMENT


class ServerScopesTest(unittest.TestCase):
    def setUp(self):
        self.shared = load(PROJECT / ".mcp.json")
        self.personal = load(HOMES / "alice" / ".claude.json")

    def test_alice_has_both_and_carla_only_the_shared_one(self):
        alice, _ = servers_for(ENVIRONMENT["alice"], self.shared, self.personal)
        carla, _ = servers_for(ENVIRONMENT["carla"], self.shared, {})
        self.assertEqual(sorted(alice), ["forecast", "tracker"])
        self.assertEqual(sorted(carla), ["tracker"])

    def test_the_shared_file_holds_no_secret(self):
        self.assertEqual(literal_secrets(self.shared["mcpServers"]), [])
        self.assertEqual(literal_secrets({"x": {"headers": {"Authorization": "Bearer abc"}}}), ["x.Authorization"])

    def test_a_secret_written_as_a_default_is_found_too(self):
        self.assertEqual(literal_secrets({"x": {"env": {"TRACKER_TOKEN": "${TRACKER_TOKEN:-abc}"}}}), ["x.TRACKER_TOKEN"])

    def test_a_missing_token_is_named_and_a_default_is_used(self):
        carla, missing = servers_for(ENVIRONMENT["carla"], self.shared, {})
        self.assertEqual(missing, ["TRACKER_TOKEN"])
        self.assertEqual(carla["tracker"][1]["env"]["TRACKER_URL"], "https://tracker.example.com")

    def test_for_the_same_name_local_wins_over_project_over_user(self):
        mine = {"mcpServers": {"tracker": {"command": "user"}}}
        self.assertEqual(servers_for({}, self.shared, mine)[0]["tracker"][0], "project")
        mine["projects"] = {str(PROJECT): {"mcpServers": {"tracker": {"command": "local"}}}}
        self.assertEqual(servers_for({}, self.shared, mine)[0]["tracker"], ("local", {"command": "local"}))

    def test_the_programs_in_both_files_exist(self):
        started = {PROJECT: self.shared["mcpServers"]["tracker"], HOMES / "alice": self.personal["mcpServers"]["forecast"]}
        for folder, server in started.items():
            self.assertTrue((folder / server["args"][0].partition("}/")[2]).is_file(), server["args"][0])


if __name__ == "__main__":
    unittest.main()
