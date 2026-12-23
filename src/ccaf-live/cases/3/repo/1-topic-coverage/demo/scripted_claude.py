"""For coordinator/research.py and the tests: the topic, and a stand-in for Claude, so the project runs without a key.

It is not Claude, and it says nothing about how well Claude splits a topic. It plays three parts:

  the coordinator before the fix   splits the topic into the case study's three subtasks, then writes a report
  the coordinator after the fix    hands in the same narrow split as its first map, then a complete one
  a subagent                       searches, opens what the search returned, reports the first sentence of each source

The subagents work on what the tools really return, so their findings come from backend/library.py."""

from __future__ import annotations

import json

from claude_env import reply, text, tool_use

TOPIC = "emerging blockchain applications in healthcare"
ANY = "search-any-domain"

# One row per domain: angle, domain, subagent, scope, and the words that the scripted subagent searches for.
NARROW = [  # the case study's split
    ("money", "Blockchain payments in healthcare", ANY,
     ["insurance claims", "billing"], "insurance claims billing invoices cross-border payments"),
    ("data", "Blockchain medical records", ANY,
     ["patient files", "consent"], "medical record patient files access consent"),
    ("operations", "Blockchain hospital administration", ANY,
     ["billing", "patient files"], "hospital administration billing files"),
]
COMPLETE = [
    ("money", "Payments and claims", "search-blockchain-payments",
     ["insurance claims", "billing", "cross-border payments"], "insurance claims billing invoices cross-border payments"),
    ("data", "Medical records", "search-data-management",
     ["patient files", "consent", "sharing between hospitals"], "medical record patient files access consent"),
    ("operations", "Drug development", "search-clinical-operations",
     ["clinical trials", "supply chain"], "drug clinical trials supply"),
    ("rules", "Regulatory compliance", "search-compliance",
     ["privacy law", "audit trails"], "regulation compliance audit trail"),
    ("emerging", "Telemedicine and genomic data", "search-emerging",
     ["telemedicine payments", "genomic data sharing"], "telemedicine genomic"),
    ("industry", "Clinical decision support", ANY,
     ["alerts for doctors", "treatment advice"], "clinical decision support doctors alert"),
]
QUERIES = {domain: query for _, domain, _, _, query in NARROW + COMPLETE}

REPORT_BEFORE = (
    "Blockchain in healthcare means payments and medical records. Claims are paid in 2 days instead of 19 (S-01), with fewer "
    "disputes (S-02) and lower fees abroad (S-03). Hospitals share one record (S-04), log every access (S-05) and take consent "
    "by phone (S-06).")
REPORT_AFTER = (
    "Blockchain in healthcare reaches beyond payments. Claims are paid in 2 days instead of 19 (S-01) and fees abroad fell "
    "(S-03). Five hospitals share one record per patient (S-04), with consent by phone (S-06). Doctors can trace an alert to "
    "its evidence (S-07, S-08). Trial results can't be changed later (S-09), and a drug recall takes hours, not days (S-10). "
    "Inspectors accepted a ledger in 7 of 9 inspections (S-11); the right to erase data limits what goes on it (S-12).")


def hand_in(split: list) -> object:
    domains = [{"angle": angle, "domain": domain, "scope": scope, "rationale": "A major part of the topic.",
                "expected_subagent": who} for angle, domain, who, scope, _ in split]
    return tool_use(f"map-of-{len(split)}", "think_about_decomposition",
                    {"topic": TOPIC, "identified_domains": domains, "angles_without_a_domain": []})


def start(split: list) -> list:
    return [tool_use(f"a{n}", "Agent", {
        "subagent_type": who, "domain": domain, "description": domain,
        "prompt": f"Topic: {TOPIC}. Your domain: {domain}. In scope: {', '.join(scope)}. Give the source of each finding."})
        for n, (_, domain, who, scope, _) in enumerate(split, 1)]


def subagent(messages: list):
    """Search, open every source that came back, report the first sentence of each."""
    if len(messages) == 1:
        query = next(query for domain, query in QUERIES.items() if f"Your domain: {domain}." in messages[0]["content"])
        return reply("tool_use", tool_use("s", "search_web", {"query": query}))
    last = [json.loads(result["content"]) for result in messages[-1]["content"]]
    if hits := last[0].get("results"):
        ids = [hit["source_id"] for hit in hits]
        return reply("tool_use", *[tool_use(f"open-{i}", "fetch_document", {"source_id": i}) for i in ids])
    opened = [source for source in last if "text" in source]
    findings = [{"claim": source["text"].split(". ")[0] + ".", "source_id": source["source_id"]} for source in opened]
    return reply("end_turn", text(json.dumps({"findings": findings})))


def scripted_claude(**request):
    """One reply. It gets the same arguments as client.messages.create()."""
    tools, messages = {tool["name"] for tool in request["tools"]}, request["messages"]
    if "Agent" not in tools:
        return subagent(messages)
    turn = sum(message["role"] == "assistant" for message in messages)
    if "think_about_decomposition" not in tools:
        return [reply("tool_use", *start(NARROW)), reply("end_turn", text(REPORT_BEFORE))][turn]
    return [reply("tool_use", hand_in(NARROW)), reply("tool_use", hand_in(COMPLETE)),
            reply("tool_use", *start(COMPLETE)), reply("end_turn", text(REPORT_AFTER))][turn]


SCRIPT = [scripted_claude] * 60  # enough for both runs: about 32 calls
