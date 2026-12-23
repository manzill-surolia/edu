"""The files Claude Code reads describe the same team as the code."""

import json
import unittest
from pathlib import Path

from subagents.team import TEAM
from tools.mcp_server import SERVER, full_name
from tools.scoped import TOOLBOX

PROJECT = Path(__file__).resolve().parents[1]


def read_agent(name: str) -> tuple[dict, str]:
    """The fields at the top of an agent file, and the prompt below them."""
    _, top, prompt = (PROJECT / ".claude" / "agents" / f"{name}.md").read_text(encoding="utf-8").split("---\n", 2)
    fields = dict(line.split(": ", 1) for line in top.strip().splitlines())
    return {k: v.strip('"') for k, v in fields.items()}, " ".join(prompt.split())


class ClaudeCodeTest(unittest.TestCase):
    def test_the_agent_files_match_the_subagents(self):
        self.assertEqual({p.stem for p in (PROJECT / ".claude" / "agents").glob("*.md")}, set(TEAM))
        for name, who in TEAM.items():
            fields, prompt = read_agent(name)
            tools = [] if fields["tools"] == "[]" else fields["tools"].split(", ")
            self.assertEqual((fields["name"], fields["description"], prompt), (name, who.description, who.prompt))
            self.assertEqual(tools, [full_name(t) for t in who.tools])

    def test_the_settings_allow_the_tools_of_the_server_in_mcp_json(self):
        settings = json.loads((PROJECT / ".claude" / "settings.json").read_text(encoding="utf-8"))
        self.assertEqual(settings["permissions"]["allow"], [full_name(name) for name in TOOLBOX])
        servers = json.loads((PROJECT / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]
        self.assertEqual(servers[SERVER]["args"], ["-m", "tools.mcp_server"])


if __name__ == "__main__":
    unittest.main()
