"""For descriptions/document_desk.py and the tests: six labelled questions, and a stand-in for Claude.

The stand-in is not Claude, and what it picks says nothing about how often Claude picks right. It gives each tool a point
for every word that the question shares with its description, and takes the first tool of the list when nothing stands
out. So its picks depend on the words that the code really sent: make a description vague again, and they go wrong again."""

import re

from claude_env import reply, text, tool_use
from descriptions.check import parts_of, pulls

# tool: the one that fits, by its new name. needs: words that have to be in what the tools sent back.
QUESTIONS = [
    {"ask": "What is the limit for lost baggage on policy LT-204?", "tool": "extract_coverage_terms", "needs": ["2000"]},
    {"ask": "Is claim TC-121 covered?", "tool": "verify_claim_against_policy", "needs": ["left unattended"]},
    {"ask": "Give me a short overview of document DOC-33.", "tool": "analyze_document", "needs": ["broken wrist"]},
    {"ask": "Load https://status.ternair.example/TA214 and tell me how late the flight was.", "tool": "retrieve_external_url",
     "needs": ["7 hours 10 minutes"]},
    {"ask": "Get the full text of document DOC-32 out of the database.", "tool": "retrieve_internal_document", "needs": ["TA-7731"]},
    {"ask": "Which of our documents mention the strike at Porto airport?", "tool": "query_document_index", "needs": ["DOC-34", "DOC-35"]},
]
SMALL = set("a an and are as at by for from give have how if in is it its me of on one or our out tell that the them this to was "
            "what which with".split())
PULL = 2  # what a word in the system prompt adds to the tool that it points at


def content_words(sentence: str) -> set[str]:
    """The words that say something, without the plural s, so that "documents" and "document" are one word."""
    return {w.removesuffix("s") for w in re.findall(r"[a-z]+", sentence.lower()) if w not in SMALL}


def said_for(tool: dict) -> set[str]:
    """What a description says for its own tool. What it is NOT for belongs to the others."""
    parts = parts_of(tool["description"])
    return content_words(" ".join(parts.get(p, "") for p in ("PURPOSE", "USE WHEN")) if parts else tool["description"])


def value_for(field: str, rule: dict, question: str) -> str:
    """The part of the question that goes into this field: what the schema asks for, or else the first address or number."""
    if "enum" in rule:
        return next((v for v in rule["enum"] if v in question.lower()), rule["enum"][0])
    named = re.findall(r"https://\S+|\b(?:LT|DOC|TC)-\d+\b", question)
    if "pattern" in rule:
        return next((n for n in named if re.fullmatch(rule["pattern"], n)), named[0] if named else question)
    if field == "query" and (looked_for := re.search(r"mention (?:the )?(.+)\?", question)):
        return looked_for[1]
    return named[0] if named else question


def scripted_claude(**request):
    """One reply. It gets the same arguments as client.messages.create()."""
    if len(request["messages"]) > 1:  # the tool's result is back
        result = request["messages"][-1]["content"][0]
        return reply("end_turn", text("The tool could not help." if result["is_error"] else "This is what the tool found."))
    question, tools = request["messages"][0]["content"], request["tools"]
    pulled = {name for _, name in pulls(request["system"], tools)}
    points = [len(said_for(t) & content_words(question)) + PULL * (t["name"] in pulled) for t in tools]
    pick = tools[points.index(max(points))]  # the first of the best, so the first of the list when all have 0
    fields = pick["input_schema"]["properties"]
    return reply("tool_use", tool_use("t1", pick["name"], {f: value_for(f, rule, question) for f, rule in fields.items()}))
