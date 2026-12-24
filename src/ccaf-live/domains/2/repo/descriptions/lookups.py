"""
The code behind the six tools: check the input, then run the look-up.

The input is checked against the tool's own schema.
call_tool() returns {"content": [...], "isError": bool}: an MCP result.
  - A failure is a result too,
    so Claude can read what was wrong and try again.
"""

from __future__ import annotations

import json
import re

from backend import documents, public_web, store
from descriptions.contracts import TOOLS

SCHEMAS = {tool["name"]: tool["input_schema"] for tool in TOOLS}


def ok(data: dict) -> dict:
    return {"content": [{"type": "text", "text": json.dumps(data)}], "isError": False}


def fail(message: str) -> dict:
    return {"content": [{"type": "text", "text": json.dumps({"error": message})}], "isError": True}


def read_result(result: dict) -> dict:
    """The JSON object that a tool sent back."""
    return json.loads(result["content"][0]["text"])


def input_problem(input_schema: dict, args: dict) -> str | None:
    """What is wrong with this input, in words that help correct it.

    None when nothing is.
    The API holds Claude to the schema only when a tool has strict: true,
    so the code looks as well.
    """
    fields = input_schema["properties"]
    if not isinstance(args, dict):
        return f"the input needs these fields: {', '.join(fields)}"
    if unknown := sorted(set(args) - set(fields)):
        return f"no field called {', '.join(unknown)}; the fields are {', '.join(fields)}"
    for name, rule in fields.items():
        value = args.get(name)
        if rule["type"] == "number":  # True counts as a number in Python, but not here
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not rule["minimum"] <= value <= rule["maximum"]:
                return f"{name} can't be {value!r}. {rule['description']}"
            continue
        if not isinstance(value, str) or not value.strip():
            return f"{name} is missing. {rule['description']}"
        if "enum" in rule and value not in rule["enum"]:
            return f"{name} can't be {value!r}. One of: {', '.join(rule['enum'])}"
        if "pattern" in rule and not re.fullmatch(rule["pattern"], value):
            return f"{name} can't be {value!r}. {rule['description']}"
    return None


def extract_coverage_terms(policy_id: str, cover: str) -> dict:
    covers = documents.policy_terms(policy_id)["covers"]
    if cover not in covers:
        raise LookupError(f"policy {policy_id} has no {cover} cover; it has {', '.join(covers)}")
    return {"policy_id": policy_id, "cover": cover, **covers[cover]}


def analyze_document(document_id: str) -> dict:
    doc = documents.document(document_id)
    return {"document_id": document_id, "title": doc["title"], "summary": doc["about"]}


def verify_claim_against_policy(claim_id: str) -> dict:
    """The policy's text decides. What can be paid is the amount up to the limit, less the deductible."""
    claim = store.claim(claim_id)
    policy = documents.policy_terms(claim["policy_id"])
    terms = policy["covers"].get(claim["cover"])
    if not policy["starts"] <= claim["date"] <= policy["ends"]:
        why_not = f"{claim['date']} is outside the policy's dates, {policy['starts']} to {policy['ends']}"
    elif terms is None:
        why_not = f"the policy has no {claim['cover']} cover"
    elif claim["circumstance"] and claim["circumstance"] in terms["not_covered"]:
        why_not = f"the policy leaves this out: {terms['not_covered']}"
    else:
        why_not = ""
    payable = 0 if why_not else max(0, min(claim["amount"], terms["limit"]) - terms["deductible"])
    return {"claim_id": claim_id, "policy_id": claim["policy_id"], "is_covered": not why_not,
            "reason": why_not or f"{claim['what']}: inside the {claim['cover']} cover", "payable": payable,
            "source_quote": terms["source_quote"] if terms else None}


def retrieve_internal_document(document_id: str) -> dict:
    doc = documents.document(document_id)
    return {"document_id": document_id, "title": doc["title"], "text": doc["text"]}


def query_document_index(query: str) -> dict:
    matches = documents.search(query)
    return {"query": query, "matches": matches, "total": len(matches)}


HANDLERS = {"extract_coverage_terms": extract_coverage_terms, "analyze_document": analyze_document,
            "verify_claim_against_policy": verify_claim_against_policy, "retrieve_external_url": public_web.page,
            "retrieve_internal_document": retrieve_internal_document, "query_document_index": query_document_index}


def call_tool(name: str, args: dict) -> dict:
    """Run one tool. Always returns a result, never a crash."""
    if name not in HANDLERS:
        return fail(f"no tool called {name}")
    if problem := input_problem(SCHEMAS[name], args):
        return fail(problem)
    try:
        return ok(HANDLERS[name](**args))
    except (LookupError, ValueError) as problem:
        return fail(str(problem))
