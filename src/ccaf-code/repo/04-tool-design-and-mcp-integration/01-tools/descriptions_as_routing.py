"""
Topic 4.1 · Tool descriptions as routing mechanisms
Domain 4 · Tool Design & MCP Integration (18%)

WHAT THE EXAM TESTS
  - The model picks a tool by reading its name and description; the description IS the routing logic.
  - Overlapping tools ("search_docs" vs "search_kb") get confused unless each description says when to
    use it AND when not to (naming the sibling tool).
  - The first fix for misrouting is a better description, not few-shot examples, a classifier or fine-tuning.
  - Too many similar tools hurt selection: merge near-duplicates or split by clear, disjoint purpose.

KEY IDEAS
  - A good description answers: what it does, when to use it, when NOT to use it (and what to use instead),
    what the inputs mean, and what comes back. 3-4 sentences is normal; one line is too little.
  - Distractor: "rename the tool to something clearer" helps a little, but the description carries the weight.
  - Distractor: "force the tool with tool_choice". It hides the routing problem, and forced tool_choice
    (any/tool) is rejected on current models anyway: use tool_choice auto + a clear instruction.

RUN
  python descriptions_as_routing.py          offline: lint both tool sets, then route sample requests
  python descriptions_as_routing.py --live   ask Claude which tool it picks (needs anthropic + credentials)
"""
import os
import re
import sys

MODEL = os.environ.get("CLAUDE_MODEL", "claude-opus-5-6")

# ---------------------------------------------------------------------------
# Version 1: the tool set that misroutes.
# Two tools that both "search". Nothing tells the model which corpus holds
# what, so "How do I rotate my API key?" lands in either one at random.
# ---------------------------------------------------------------------------
VAGUE_TOOLS = [
    {"name": "search_docs", "description": "Search documents.",
     "input_schema": {"type": "object", "properties": {"q": {"type": "string"}}, "required": ["q"]}},
    {"name": "search_kb", "description": "Searches the knowledge base.",
     "input_schema": {"type": "object", "properties": {"q": {"type": "string"}}, "required": ["q"]}},
]

# ---------------------------------------------------------------------------
# Version 2: the same two tools, routed by their descriptions.
# Each one says what it covers, gives example questions, and names the other
# tool for the cases it does NOT cover. That last sentence is what removes the
# overlap: the model reads both descriptions side by side when it decides.
# ---------------------------------------------------------------------------
PRECISE_TOOLS = [
    {
        "name": "search_product_docs",
        "description": (
            "Search the public product documentation: setup guides, API reference, configuration "
            "and how-to articles. Use it for 'how do I ...' questions about using the product, e.g. "
            "'how do I rotate an API key'. Do NOT use it for a customer's own account, orders or "
            "tickets; use search_support_tickets for those. Returns up to 5 passages with their URLs."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string", "description": "Plain-language question or keywords."}},
            "required": ["query"],
        },
    },
    {
        "name": "search_support_tickets",
        "description": (
            "Search this customer's past support tickets and their resolutions, by customer id. Use it "
            "when the user refers to their own earlier problem, a ticket number or 'last time'. Do NOT "
            "use it for general how-to questions; use search_product_docs for those. Returns ticket "
            "ids, status and the resolution summary."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "customer_id": {"type": "string", "description": "Customer id, format CUS-123456."},
                "query": {"type": "string", "description": "What the earlier problem was about."},
            },
            "required": ["customer_id", "query"],
        },
    },
]

# ---------------------------------------------------------------------------
# A description lint you can run in CI over every tool you ship (MCP servers
# included). The checks mirror what the exam calls a weak description.
# ---------------------------------------------------------------------------
def lint_description(tool: dict, siblings: list[str]) -> list[str]:
    d = tool["description"]
    problems = []
    if len(d.split()) < 15:
        problems.append("too short: say what it does, when to use it and what it returns")
    if not re.search(r"\buse (it|this)\b|\bwhen\b", d, re.I):
        problems.append("no 'when to use' guidance")
    if siblings and not re.search(r"\bdo not\b|\bdon't\b|\binstead\b", d, re.I):
        problems.append("similar tools exist but it never says when NOT to use it")
    if not re.search(r"\breturns?\b", d, re.I):
        problems.append("doesn't say what comes back")
    for name, prop in tool["input_schema"].get("properties", {}).items():
        if "description" not in prop:
            problems.append(f"parameter '{name}' has no description")
    return problems


def lint(tools: list[dict], label: str) -> None:
    print(f"\n== lint: {label}")
    names = [t["name"] for t in tools]
    for t in tools:
        problems = lint_description(t, [n for n in names if n != t["name"]])
        print(f"  {t['name']}: {'OK' if not problems else '; '.join(problems)}")


# ---------------------------------------------------------------------------
# Offline stand-in for the model's choice: score each tool by how many words
# of the request appear in its description. Crude, but it shows the mechanism:
# with vague descriptions the scores tie (a coin flip); with precise ones the
# right tool wins. The real model reads meaning, not word overlap.
# ---------------------------------------------------------------------------
def fake_route(request: str, tools: list[dict]) -> str:
    words = set(re.findall(r"[a-z]+", request.lower())) - {"i", "my", "the", "a", "how", "do", "to", "about"}
    scores = {t["name"]: len(words & set(re.findall(r"[a-z]+", t["description"].lower()))) for t in tools}
    best = max(scores.values())
    winners = [n for n, s in scores.items() if s == best]
    return winners[0] if len(winners) == 1 else f"TIE {winners} (misroute risk)"


REQUESTS = [
    "How do I rotate an API key?",
    "My ticket from last time about billing was never resolved",
]


def live_route(request: str, tools: list[dict]) -> str:
    import anthropic  # imported here so the offline demo needs no package

    client = anthropic.Anthropic()
    # tool_choice auto (the default): the model decides from the descriptions alone.
    resp = client.messages.create(
        model=MODEL, max_tokens=1024, tools=tools,
        system="Customer id for this session: CUS-000042.",
        messages=[{"role": "user", "content": request}],
    )
    picked = [b.name for b in resp.content if b.type == "tool_use"]
    return ", ".join(picked) or f"no tool (stop_reason={resp.stop_reason})"


if __name__ == "__main__":
    route = live_route if "--live" in sys.argv else fake_route
    lint(VAGUE_TOOLS, "vague tools")
    lint(PRECISE_TOOLS, "precise tools")
    for label, tools in (("vague", VAGUE_TOOLS), ("precise", PRECISE_TOOLS)):
        print(f"\n== routing with {label} descriptions")
        for r in REQUESTS:
            print(f"  {r!r:60} -> {route(r, tools)}")
