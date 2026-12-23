"""
D2.4 · The set-up as it was: every developer keeps a list of servers at home, and one server does what GitHub's does already

Kept to compare with .mcp.json on the same questions; nothing else uses it. OLD_HOMES is what stood in three ~/.claude.json
files. find_issue is the one tool of the "issues" server that the team had built for itself.
"""

from __future__ import annotations

from backend import issue_tracker
from descriptions.contracts import schema

# Step 1: Look at who has which server. Nobody shares anything: each developer hears about a server from a
# colleague, copies it and names it. So the copies grow apart, and a new colleague has nothing at all.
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
    # Step 7: Take the server that exists for a standard tool. This one was quick to write and looks right. But the list
    # comes in pages of 30 and has pull requests in it. GitHub's own server knows that, and GitHub keeps it up to date.
    asked = issue_tracker.words_of(words)
    matches = [entry for entry in issue_tracker.page(1) if asked and asked <= issue_tracker.words_of(entry["title"])]  # WRONG on purpose
    return {"words": words, "matches": matches, "total": len(matches)}
