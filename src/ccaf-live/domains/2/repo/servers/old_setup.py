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

#   Good practice: Keep the team's MCP servers in one shared .mcp.json in the project, so every Claude Code session sees the same tools with the same descriptions.

#   Bad practice: Each developer keeping a private server list, as OLD_HOMES does: the copies drift apart, one holds a plain-text token, and one question gets three answers.

# Step 1:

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


#   Good practice: Use the maintained MCP server of the vendor or the community for standard services such as GitHub, and build your own only for your team's own workflows.

#   Bad practice: A home-built server like find_issue: it reads only the first page of 30 entries, so an older issue such as #7 is never found, and it still looks right.

def find_issue(words: str) -> dict:
    # Step 7:

    asked = issue_tracker.words_of(words)
    # issue_tracker.page(1) is only the 30 newest entries, pull requests among them, so an older issue on page 2, such as #7, is never searched.
    matches = [entry for entry in issue_tracker.page(1) if asked and asked <= issue_tracker.words_of(entry["title"])]  # WRONG on purpose
    return {"words": words, "matches": matches, "total": len(matches)}
