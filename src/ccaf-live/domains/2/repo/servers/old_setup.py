"""
The old set-up: a server list per home, and a home-built issue search.

Kept to compare with .mcp.json on the same questions; nothing else uses it.
  - OLD_HOMES is what stood in three ~/.claude.json files.
  - find_issue is the one tool of the "issues" server the team built,
    though GitHub's own server does it already.
"""

from __future__ import annotations

from backend import issue_tracker
from descriptions.contracts import schema

# Step 1: The old way: no shared team tooling, only a server list in each developer's ~/.claude.json.
#
#   Each developer kept a list of servers at home, so nobody saw what the others had, and the copies grew apart. Priya has the claims server and an issues server with a token in plain text, Tomas a copy from March with the old tool texts, and Lena, on her first day, nothing. Asked the same question about policy LT-204, the three sessions end three different ways.
#
#   Good practice: Keep the team's MCP servers in one shared .mcp.json in the project, so every Claude session sees the same tools with the same descriptions.
#   Bad practice: Each developer keeping a private server list, as OLD_HOMES does: the copies drift apart, one holds a plain-text token, and one question gets three answers.
#
#   There is no fix in this step: it only shows the problem, and Steps 2 to 8 are the fix. OLD_HOMES holds the three home files, and secret_findings(servers) finds Priya's plain-text token in them.
OLD_HOMES = {
    # Priya: the claims server, and an issues server with its GitHub token written in plain text.
    "Priya": {"mcpServers": {
        "claims": {"command": "python", "args": ["/home/priya/claims/server.py"]},
        "issues": {"command": "python", "args": ["/home/priya/issues/server.py"],
                   "env": {"GITHUB_TOKEN": "a-token-in-plain-text"}}}},  # WRONG on purpose: a file that gets passed around
    # Tomas copied a server in March, and it still has the old tool texts.
    "Tomas": {"mcpServers": {
        "larkway": {"command": "python", "args": ["/home/tomas/copy-from-march/server.py"]}}},
    # Lena has no server at all.
    "Lena": {"mcpServers": {}},  # her first day
}

ISSUE_TOOLS = [{"name": "find_issue", "description": "Finds an issue in our repository by its words.",
                "input_schema": schema(words={"type": "string", "description": "One to three words of the title"})}]


def find_issue(words: str) -> dict:
    # Step 7: Choose existing community MCP servers over custom implementations for standard integrations.
    #
    #   Issues live on GitHub, a standard integration, and GitHub keeps its own MCP server current. The team's home-built find_issue was quick to write and looks right, but GitHub sends the list in pages of 30 with pull requests mixed in, and issue #7 about the payout letter is on page 2, so this search never finds it.
    #
    #   Good practice: Use the maintained MCP server of the vendor or the community for standard services such as GitHub, and build your own only for your team's own workflows.
    #   Bad practice: A home-built server like find_issue: it reads only the first page of 30 entries, so an older issue such as #7 is never found, and it still looks right.
    #
    #   So .mcp.json now has GitHub's own server for issues, reserving custom servers for team-specific workflows such as the claims server; find_issue(words) stays here to show what the home-built one misses.
    # issue_tracker.words_of(words) turns the question's words into a set, to compare with the words of each title.
    asked = issue_tracker.words_of(words)
    # issue_tracker.page(1) is only the 30 newest entries, pull requests among them, so an older issue on page 2, such as #7, is never searched.
    matches = [entry for entry in issue_tracker.page(1) if asked and asked <= issue_tracker.words_of(entry["title"])]  # WRONG on purpose
    return {"words": words, "matches": matches, "total": len(matches)}
