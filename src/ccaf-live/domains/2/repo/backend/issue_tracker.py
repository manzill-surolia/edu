"""
The pretend GitHub: the open issues of larkway/claims-portal, the repository of the insurer's own software.

Two ways lead to them, as with the real one. page() is the REST list: 30 entries a page, the newest first, and pull requests
are in it too. TOOLS and call_tool() stand in for GitHub's own MCP server, with two of its tools and fewer input fields.
"""

from __future__ import annotations

import re

OWNER, REPO = "larkway", "claims-portal"
PER_PAGE = 30  # what the real list gives when nobody asks for more

NAMED = {
    7: {"title": "Payout letter shows the deductible twice", "assignee": "tomas"},
    15: {"title": "Claim form: the date field takes 31 February", "assignee": None},
    24: {"title": "Search in the archive is slow on Mondays", "assignee": "priya"},
    38: {"title": "New logo in the payout letter", "assignee": "lena", "pull_request": True},
}
# 41 open entries. The ones without a name of their own are the small pull requests of a bot.
ENTRIES = [{"number": n, "state": "open", **NAMED.get(n, {"title": f"Raise library {n} to its next version", "assignee": None,
                                                         "pull_request": True})} for n in range(1, 42)]


def page(number: int = 1) -> list[dict]:
    """GET /repos/larkway/claims-portal/issues?page=<number>"""
    newest_first = ENTRIES[::-1]
    return newest_first[(number - 1) * PER_PAGE:number * PER_PAGE]


def words_of(text: str) -> set[str]:
    return {word for word in re.findall(r"[a-z]+", text.lower()) if len(word) > 3}


# ---------------------------------------------------------------------------
# GitHub's MCP server, as far as this project needs it.
# ---------------------------------------------------------------------------
TOOLS = [
    {"name": "search_issues",
     "description": "Search for issues in GitHub repositories by their words. Already scoped to is:issue, so it returns no pull requests.",
     "input_schema": {"type": "object", "required": ["query"], "properties": {
         "query": {"type": "string", "description": "What the issue is about, in a few words"},
         "owner": {"type": "string", "description": f"Optional repository owner, such as {OWNER}"},
         "repo": {"type": "string", "description": f"Optional repository name, such as {REPO}"}}}},
    {"name": "issue_read",
     "description": "Get information about a specific issue in a GitHub repository.",
     "input_schema": {"type": "object", "required": ["owner", "repo", "issue_number"], "properties": {
         "owner": {"type": "string", "description": "The owner of the repository"},
         "repo": {"type": "string", "description": "The name of the repository"},
         "issue_number": {"type": "number", "description": "The number of the issue"}}}},
]


def call_tool(name: str, args: dict) -> dict:
    """What GitHub's server answers: every issue is searched, on whatever page of the list it is."""
    repo = (args.get("owner") or OWNER, args.get("repo") or REPO)
    if repo != (OWNER, REPO):
        raise LookupError(f"Not Found: {'/'.join(map(str, repo))}")
    if name == "search_issues":
        asked = words_of(str(args.get("query") or ""))
        if not asked:
            raise ValueError("query is missing: what is the issue about?")
        found = [e for e in ENTRIES if "pull_request" not in e and len(asked & words_of(e["title"])) * 2 >= min(len(asked), 4)]
        return {"total_count": len(found), "items": found}
    if name == "issue_read":
        entry = next((e for e in ENTRIES if e["number"] == args.get("issue_number")), None)
        if entry is None:
            raise LookupError(f"Not Found: issue {args.get('issue_number')}")
        return dict(entry)
    raise LookupError(f"no tool called {name}")
