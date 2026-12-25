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
# Claude Code loads the tools' names and this text first, and a tool's description when the model looks for it.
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


#   Good practice: Say in an MCP tool's description what it finds that built-in tools such as Grep can't, because the model picks among all its tools by their descriptions.

#   Bad practice: Leaving the search tool's text plain: the model uses Grep on data that isn't in files, gets "No matches", and reports it as a true answer.

# beside_grep(): adds to a tool's text what it finds that Grep can't.
#   def beside_grep(...)  makes a function with this name
#   tool: dict            input: one tool: name, description, input_schema
#   -> dict               returns the tool as a new dict; only the search
#                         tool, "query_document_index", gets a longer text
def beside_grep(tool: dict) -> dict:
    # Step 8:

    # We take the tool's three sentences from BEYOND_GREP with get(), or three empty texts for a tool that has none.
    #   BEYOND_GREP.get(A, B)       the value under the key A, or else B
    #   tool["name"]                the key, such as "query_document_index"
    #   ("", "", "")                three empty texts, for the other tools
    #   purpose, use_when, returns  fills three names at once, in this order
    purpose, use_when, returns = BEYOND_GREP.get(tool["name"], ("", "", ""))

    # We start an empty list for the description's lines; each sentence will go at the end of its own line.
    lines = []

    # We go through the description's lines one by one (splitlines() cuts the text at each line break).
    for line in tool["description"].splitlines():
        # If this is the PURPOSE line and the tool has a sentence for it, we keep that sentence, after a space, in purpose_text.
        if line.startswith("PURPOSE: ") and purpose:
            purpose_text = f" {purpose}"
        else:
            # If not, we set purpose_text to "", so nothing is added for PURPOSE.
            purpose_text = ""

        # If this is the USE WHEN line and the tool has a sentence for it, we keep it in use_when_text, after " Or: ".
        if line.startswith("USE WHEN: ") and use_when:
            use_when_text = f" Or: {use_when}"
        else:
            # If not, we set use_when_text to "", so nothing is added for USE WHEN.
            use_when_text = ""

        # If this is the RETURNS line and the tool has a sentence for it, we keep it in returns_text; it stands in brackets, so check.py still reads just the fields.
        if line.startswith("RETURNS: ") and returns:
            returns_text = f" {returns}"
        else:
            # If not, we set returns_text to "", so nothing is added for RETURNS.
            returns_text = ""

        # We append the line with the three texts behind it (+ joins texts); at most one of them is not empty.
        lines.append(line + purpose_text + use_when_text + returns_text)

    # We return the same tool with the longer description (`|` merges two dicts); SERVED holds all six.
    #   "\n".join(lines)      the lines as one text again, one under another
    #   {"description": ...}  a small dict with only the new description
    #   tool | {...}          a new dict with the tool's keys; the new
    #                         description takes the place of the old one
    return tool | {"description": "\n".join(lines)}


SERVED = [beside_grep(tool) for tool in TOOLS]  # what tools/list sends: the contracts, and what Grep can't see


#   Good practice: Offer a short, seldom-changing list as an MCP resource that the model reads once, instead of making it call a tool for each item just to see what exists.

#   Bad practice: Making the model call a tool ten times only to see what each of ten policies pays: slow and costly, when one read of a resource would show it all.

# catalog(): makes the resource policy://catalog: all policies, in short.
#   def catalog()  makes a function with this name and no input
#   -> dict        returns {"as_of": the day, "policies": [...]}
def catalog() -> dict:
    # Step 6:

    # We read the full terms of every policy in the store, one by one, with documents.policy_terms() (the brackets are a short for loop).
    #   for policy_id in store.POLICIES    each policy number: "LT-204"
    #   documents.policy_terms(policy_id)  that policy's dates and covers
    #   [...]                              a new list: a dict for each one
    policies = [documents.policy_terms(policy_id) for policy_id in store.POLICIES]

    # We start an empty list for the shorter policies.
    result = []

    # We go through the policies one by one.
    for policy in policies:
        # We start an empty dict for this policy's covers.
        covers = {}

        # For each kind of cover in policy["covers"], we go through its name and its terms with items().
        #   policy["covers"]  the policy's covers: "baggage" -> its terms
        #   .items()          gives pairs: a cover's name and its terms
        #   cover, terms      takes each pair apart into two names
        for cover, terms in policy["covers"].items():
            # The copy keeps only the limit, the deductible and what is not covered.
            covers[cover] = {
                "limit": terms["limit"],
                "deductible": terms["deductible"],
                "not_covered": terms["not_covered"],
            }

        # policy.copy() leaves the policy's own text as it is; only the copy gets the shorter covers.
        new_policy = policy.copy()

        # We put the shorter covers into the copy.
        new_policy["covers"] = covers

        # We add the copy to the result with append.
        result.append(new_policy)

    # We return the policies with as_of (payouts.TODAY), which dates the copy, as it can be old by the time the model reads it.
    return {"as_of": payouts.TODAY, "policies": result}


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
