"""
Larkway's own MCP server: six document tools, all policies as a resource.

  python -m servers.claims_server   waits for an MCP client on stdin.
                                    Needs: pip install -r requirements.txt

.mcp.json only says how to start it.
  - Claude Code and the Agent SDK then ask what it has:
    TOOLS (tools/list) and RESOURCES (resources/list).
  - Claude gets the texts of descriptions/contracts.py, and for the
    search tool a sentence on what Claude Code's Grep can't see.
No issue tool here: GitHub's server has that.
  - This one does what only Larkway can do.
"""

from __future__ import annotations

import json

from backend import documents, payouts, store
from descriptions.contracts import TOOLS
from descriptions.lookups import call_tool

NAME = "claims"
CATALOG = "policy://catalog"
# Claude Code loads the tools' names and this text first, and a tool's description when Claude looks for it.
INSTRUCTIONS = ("The policies, claims and documents of Larkway Travel Insurance: what a policy pays, whether a claim is covered, "
                "what a document says. Look here for every question with a number such as LT-204, TC-118 or DOC-31. "
                "Our documents are not files, so Grep can't find them: search them with query_document_index. "
                f"For many policies at once read the resource {CATALOG}.")
# What a search tool finds that Claude Code's own Grep can't: one more sentence each for its PURPOSE, USE WHEN and RETURNS.
# The one for RETURNS stands in brackets, so that RETURNS still lists just the fields (descriptions/check.py).
BEYOND_GREP = {"query_document_index": (
    "They are in our claims system, not files in a folder, so Grep, Glob and Read can't see them: this tool searches all of them, "
    "policies, claim forms, letters and reports.",
    "someone asks where our documents say something. Grep finds nothing there, and its \"No matches\" would look like an answer.",
    "(No file paths and lines as from Grep: each match names its document_id, which retrieve_internal_document opens.)")}
RESOURCES = [{"uri": CATALOG, "name": "All policies", "mimeType": "application/json",
              "description": "Every policy with its dates, and for each kind of cover the limit per trip, the deductible (dollars) "
                             "and what is not covered. Read it once for a question about several claims or policies. It is a copy "
                             "from the day in as_of: for one payout use the tool verify_claim_against_policy."}]


def beside_grep(tool: dict) -> dict:
    # Step 8: Say in the search tool's text what it finds that Grep can't.
    #   Why: in Claude Code, Grep is on the same list, and it reads files.
    #   - Our documents are no files: Grep says "No matches found".
    #   - PURPOSE and USE WHEN say so; RETURNS, a document_id per match.
    #   - With tool search, INSTRUCTIONS load first and say it too.
    purpose, use_when, returns = BEYOND_GREP.get(tool["name"], ("", "", ""))
    lines = [line + (f" {purpose}" if line.startswith("PURPOSE: ") and purpose else "")
             + (f" Or: {use_when}" if line.startswith("USE WHEN: ") and use_when else "")
             + (f" {returns}" if line.startswith("RETURNS: ") and returns else "") for line in tool["description"].splitlines()]
    return tool | {"description": "\n".join(lines)}


SERVED = [beside_grep(tool) for tool in TOOLS]  # what tools/list sends: the contracts, and what Grep can't see


def catalog() -> dict:
    # Step 6: Offer the policies as one resource to read.
    #   Why: else Claude would ask for them piece by piece.
    #   - The list is short, seldom changes, and reading changes nothing.
    #   - The policies' own texts are the source.
    policies = [documents.policy_terms(policy_id) for policy_id in store.POLICIES]
    return {"as_of": payouts.TODAY, "policies": [
        policy | {"covers": {cover: {field: terms[field] for field in ("limit", "deductible", "not_covered")}
                             for cover, terms in policy["covers"].items()}} for policy in policies]}


def read_resource(uri: str) -> str:
    if uri != CATALOG:
        raise LookupError(f"no resource {uri}. There is one: {CATALOG}")
    return json.dumps(catalog())


# ---------------------------------------------------------------------------
# The same lists over the real protocol.
# The scripted runs never come here, so they need no package.
# ---------------------------------------------------------------------------
def build():
    from mcp import types
    from mcp.server.lowlevel import Server
    from mcp.shared.exceptions import MCPError

    async def list_tools(context, params) -> types.ListToolsResult:
        read_only = types.ToolAnnotations(read_only_hint=True)  # true for all six: Claude Code may run such calls side by side
        return types.ListToolsResult(tools=[types.Tool(name=t["name"], description=t["description"], input_schema=t["input_schema"],
                                                       annotations=read_only) for t in SERVED])

    async def run_tool(context, params) -> types.CallToolResult:
        result = call_tool(params.name, params.arguments or {})
        return types.CallToolResult(content=[types.TextContent(type="text", text=part["text"]) for part in result["content"]],
                                    is_error=result["isError"])

    async def list_resources(context, params) -> types.ListResourcesResult:
        return types.ListResourcesResult(resources=[types.Resource(uri=r["uri"], name=r["name"], description=r["description"],
                                                                   mime_type=r["mimeType"]) for r in RESOURCES])

    async def read(context, params) -> types.ReadResourceResult:
        try:
            text = read_resource(str(params.uri))
        except LookupError as problem:
            raise MCPError(types.INVALID_PARAMS, str(problem)) from None
        return types.ReadResourceResult(contents=[
            types.TextResourceContents(uri=params.uri, mime_type="application/json", text=text)])

    return Server(NAME, instructions=INSTRUCTIONS, on_list_tools=list_tools, on_call_tool=run_tool,
                  on_list_resources=list_resources, on_read_resource=read)


async def serve() -> None:
    from mcp.server.stdio import stdio_server

    server = build()
    async with stdio_server() as (reader, writer):
        await server.run(reader, writer, server.create_initialization_options())


if __name__ == "__main__":
    import asyncio

    asyncio.run(serve())
