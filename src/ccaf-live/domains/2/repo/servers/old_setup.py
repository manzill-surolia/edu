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

# Step 1: Don't let each developer keep a server list at home.
#   Why: nobody shares anything, so the copies grow apart.
#   - Each developer hears of a server, copies it and names it.
#   - A new colleague has nothing at all.
OLD_HOMES = {
    "Priya": {"mcpServers": {
        "claims": {"command": "python", "args": ["/home/priya/claims/server.py"]},
        "issues": {"command": "python", "args": ["/home/priya/issues/server.py"],
                   "env": {"GITHUB_TOKEN": "a-token-in-plain-text"}}}},  # WRONG on purpose: a file that gets passed around
    "Tomas": {"mcpServers": {
        "larkway": {"command": "python", "args": ["/home/tomas/copy-from-march/server.py"]}}},
    "Lena": {"mcpServers": {}},  # her first day
}

ISSUE_TOOLS = [{"name": "find_issue", "description": "Finds an issue in our repository by its words.",
                "input_schema": schema(words={"type": "string", "description": "One to three words of the title"})}]


def find_issue(words: str) -> dict:
    # Step 7: Don't build your own server for a standard tool.
    #   Why: GitHub's own server knows the details, and GitHub keeps it current.
    #   - This one was quick to write and looks right.
    #   - But the list comes in pages of 30 and has pull requests in it.
    asked = issue_tracker.words_of(words)
    matches = [entry for entry in issue_tracker.page(1) if asked and asked <= issue_tracker.words_of(entry["title"])]  # WRONG on purpose
    return {"words": words, "matches": matches, "total": len(matches)}
