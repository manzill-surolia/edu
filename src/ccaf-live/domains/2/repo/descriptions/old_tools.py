"""
The same six tools as they were: one short sentence each, any text in.

Kept to compare with descriptions/contracts.py; nothing else uses them.
  - The look-ups behind them are the same.
  - The input is not: every field takes any text,
    so nothing tells Claude what belongs in it.
"""

from __future__ import annotations

import re

from descriptions.contracts import schema
from descriptions.lookups import call_tool, fail, ok, read_result

TEXT = {"type": "string"}

# Step 1: The old way: minimal descriptions lead to unreliable selection among similar tools.
#
#   Claude never sees the code behind a tool, only its name, its description and its input fields: the description is the primary mechanism LLMs use for tool selection. Here each of the six tools got one short sentence, and five of the six sentences use only the word "document" or "content" for what they work on. So when a colleague asks "What is the limit for lost baggage on policy LT-204?", nothing says which tool holds a limit, and in the scripted run Claude picks analyze_content and gets a summary with no limit in it.
#
#   Good practice: Write each tool's description as Claude's only manual, because Claude picks a tool by its name, description and input fields alone, never by its code.
#   Bad practice: One short sentence per tool, as OLD_TOOLS has: tools that all say "document" look alike, and Claude picks one that returns no figure for the question.
#
#   There is no fix in this step: it only shows the problem, and Steps 2 to 7 are the fix. OLD_TOOLS lists the six old tools, and call_old_tool(name, args) runs the same look-ups behind them as the new tools do.
OLD_TOOLS = [
    # analyze_content and extract_coverage_terms both work on documents and take any text: neither sentence says which gives figures, or what goes in.
    {"name": "analyze_content", "description": "Analyzes document content and returns findings", "input_schema": schema(content=TEXT)},
    {"name": "extract_coverage_terms", "description": "Extracts coverage terms from documents", "input_schema": schema(content=TEXT)},
    {"name": "verify_claim_against_policy", "description": "Verifies claims", "input_schema": schema(claim_data=TEXT, policy_data=TEXT)},
    # The three look-ups say only "get", and schema(url=TEXT) and the rest take any text, so a web address can go to load_document.
    {"name": "fetch_url", "description": "Retrieves content from URLs", "input_schema": schema(url=TEXT)},
    {"name": "load_document", "description": "Loads documents from storage", "input_schema": schema(path=TEXT)},
    {"name": "search_documents", "description": "Searches document database", "input_schema": schema(query=TEXT)},
]

# The old name -> the name it has now. The other two kept theirs.
RENAMED = {"analyze_content": "analyze_document", "fetch_url": "retrieve_external_url",
           "load_document": "retrieve_internal_document", "search_documents": "query_document_index"}


def number_in(text: str, kinds: str) -> str:
    """The first number of one of these kinds (LT, DOC, TC) in a text, or ""."""
    found = re.search(rf"\b(?:{kinds})-\d+\b", text)
    return found[0] if found else ""


def call_old_tool(name: str, args: dict) -> dict:
    """What the old tools did with whatever text they got."""
    given = " ".join(str(value) for value in args.values())
    if name == "analyze_content":
        document_id = number_in(given, "LT|DOC")
        if not document_id:
            return ok({"findings": f"A short text of {len(given.split())} words. It names no document."})
        result = call_tool("analyze_document", {"document_id": document_id})
        return result if result["isError"] else ok({"findings": read_result(result)["summary"]})
    if name == "extract_coverage_terms":
        policy_id = number_in(given, "LT")
        covers = ("medical", "baggage", "cancellation", "delay")
        results = [call_tool(name, {"policy_id": policy_id, "cover": cover}) for cover in covers] if policy_id else []
        terms = [read_result(r) for r in results if not r["isError"]]
        return ok({"terms": terms}) if terms else fail("no terms found")
    if name == "verify_claim_against_policy":
        return call_tool(name, {"claim_id": number_in(given, "TC")})
    if name == "fetch_url":
        result = call_tool("retrieve_external_url", {"url": given})
        return fail("could not fetch the URL") if result["isError"] else result
    if name == "load_document":
        result = call_tool("retrieve_internal_document", {"document_id": given})
        return fail(f"no such file: {given}") if result["isError"] else result
    if name == "search_documents":
        return call_tool("query_document_index", {"query": given})
    return fail(f"no tool called {name}")
