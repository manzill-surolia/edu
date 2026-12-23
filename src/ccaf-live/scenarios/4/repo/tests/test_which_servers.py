"""S4.3: who gets which server, and what happens to a secret."""

import unittest

from demo.developers import PROJECT
from mcp_server.which_servers import ROOT, agent_options, expand, load, merge, servers_by_scope


class ServersTest(unittest.TestCase):
    def setUp(self):
        self.asha = merge(servers_by_scope(load(ROOT / "home-example" / ".claude.json"), PROJECT))
        self.ben = merge(servers_by_scope({}, PROJECT))

    def test_a_personal_entry_wins_for_its_owner_only(self):
        self.assertEqual(self.asha["code-index"][0], "local")
        self.assertEqual(self.ben["code-index"][0], "project")
        self.assertNotIn("memory", self.ben)

    def test_local_beats_project_beats_user(self):
        scopes = {scope: {"x": {"command": scope}} for scope in ("local", "project", "user")}
        self.assertEqual(merge(scopes)["x"][0], "local")
        self.assertEqual(merge({**scopes, "local": {}})["x"][0], "project")

    def test_the_token_is_a_variable_and_a_missing_one_is_reported(self):
        header = self.ben["github"][1]["headers"]["Authorization"]
        self.assertEqual(header, "Bearer ${GITHUB_PAT}")
        missing = set()
        self.assertEqual(expand(header, {}, missing), header)  # left as written
        self.assertEqual(missing, {"GITHUB_PAT"})
        self.assertEqual(expand(header, {"GITHUB_PAT": "abc"}, set()), "Bearer abc")

    def test_a_default_is_used_only_when_the_variable_is_not_set(self):
        self.assertEqual(expand("${DEPOT_PYTHON:-python}", {}, set()), "python")
        self.assertEqual(expand("${DEPOT_PYTHON:-python}", {"DEPOT_PYTHON": "python3"}, set()), "python3")

    def test_the_agent_may_call_the_tool_under_its_full_name(self):
        self.assertIn("mcp__code-index__find_callers", agent_options({})["allowed_tools"])


if __name__ == "__main__":
    unittest.main()
