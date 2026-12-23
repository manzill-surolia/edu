"""
The research team shared by the pages: its sources, its tools, its subagents and the loop that runs one of them.

Every source here is INVENTED for this example (the cities, the institutes and the numbers), so don't quote it.
In a real system search_web would be the Agent SDK's built-in WebSearch tool or your own search API.
"""

from __future__ import annotations

import json
import re
import textwrap

from claude_env import MODEL

QUESTION = "How do cities cut heat in summer, and what works best?"
MAX_ROUNDS = 10  # safety net only; a subagent normally stops at end_turn

SOURCES = [
    {"kind": "web", "url": "https://example.org/street-trees-afternoon", "published": "2025-06-12",
     "title": "Street trees and afternoon air temperature", "publisher": "Northfield Climate Lab",
     "text": "In July 2024 we measured air temperature at 14:00 in 12 districts. Streets with 40% tree cover were "
             "1.6 °C cooler than streets with less than 10%. Sensors were 2 m above the pavement."},
    {"kind": "web", "url": "https://example.com/trees-city-average", "published": "2025-03-03",
     "title": "Street trees and the city-wide average temperature", "publisher": "Harbour University Urban Group",
     "text": "Using satellite and station data for July 2024, we estimate that raising tree cover from 10% to 40% "
             "lowers the city-wide air temperature by 0.7 °C, averaged over a full day."},
    {"kind": "web", "url": "https://example.org/cool-roofs-eastvale", "published": "2024-10-20",
     "title": "Reflective roofs in Eastvale: first-year results", "publisher": "Eastvale Housing Office",
     "text": "Reflective paint on 240 roofs lowered top-floor indoor temperature by 2.1 °C in August 2024. "
             "Street-level air temperature did not change measurably."},
    {"kind": "web", "url": "https://example.org/pale-pavement", "published": "2024-11-08",
     "title": "Pale pavement and shade sails: a street trial", "publisher": "Rivermouth Streets Department",
     "text": "The surface of pale pavement was 5 °C cooler at 15:00 in July 2024, but pedestrians received more "
             "reflected heat. Under shade sails the surface was 11 °C cooler and the air 0.4 °C cooler."},
    {"kind": "web", "url": "https://example.com/cooling-centres-survey", "published": "2025-08-05",
     "title": "Who uses cooling centres?", "publisher": "Rivermouth Health Watch",
     "text": "In a survey of 900 residents over 70, 31% knew where their nearest cooling centre was. "
             "Opening after 18:00 was the change they asked for most."},
    {"kind": "document", "name": "rivermouth-heat-plan.pdf", "url": "https://example.org/docs/rivermouth-heat-plan.pdf",
     "published": "2025-02-10", "title": "Rivermouth heat plan", "publisher": "City of Rivermouth",
     "text": "Heat-related ambulance calls fell from 412 in summer 2022 to 298 in summer 2024. Phone calls to residents "
             "living alone started in 2023. The plan costs $1.8 million a year, of which $1.1 million is for street trees."},
    {"kind": "document", "name": "eastvale-budget.pdf", "url": "https://example.org/docs/eastvale-budget.pdf",
     "published": "2025-01-15", "title": "Eastvale cooling budget", "publisher": "City of Eastvale",
     "text": "Roof painting cost $14 per square metre. A street tree cost $900 to plant and $45 a year to water."},
]


def show(line: str) -> None:
    """Print a long line wrapped for a narrow terminal."""
    print(textwrap.fill(line, width=54, subsequent_indent="    ", break_long_words=False, break_on_hyphens=False))


def source_at(url: str) -> dict | None:
    return next((s for s in SOURCES if s["url"] == url), None)


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------
class ToolError(Exception):
    """A tool failure with details the caller can act on."""

    def __init__(self, **info):
        super().__init__(info.get("message", "tool failed"))
        self.info = info


TOO_COMMON = {"city", "cities", "heat", "summer", "what", "with", "from", "does", "work", "best", "that", "their"}


def words_of(text: str) -> set[str]:
    """First 5 letters of each longer word, so 'roof' and 'roofs', 'cool' and 'cooling' mostly match."""
    return {w[:5].rstrip("s") for w in re.findall(r"[a-z]{4,}", text.lower()) if w not in TOO_COMMON}


def search_web(query: str) -> dict:
    """A tiny keyword search. An empty list means: the search ran and nothing matched."""
    wanted = words_of(query)
    hits = [(len(wanted & words_of(s["title"] + " " + s["text"])), s) for s in SOURCES if s["kind"] == "web"]
    hits = sorted((h for h in hits if h[0]), key=lambda h: -h[0])[:3]
    return {"results": [{k: s[k] for k in ("title", "publisher", "url", "published", "text")} for _, s in hits]}


def read_document(name: str) -> dict:
    doc = next((s for s in SOURCES if s.get("name") == name), None)
    if doc is None:
        names = [s["name"] for s in SOURCES if s["kind"] == "document"]
        raise ToolError(errorCategory="validation", isRetryable=False, message=f"No document {name}. Available: {names}")
    return {k: doc[k] for k in ("title", "publisher", "url", "published", "text")}


def define(name: str, description: str, /, **props: dict) -> dict:
    """A tool definition for the Messages API. strict: the input always matches the schema."""
    return {"name": name, "description": description, "strict": True,
            "input_schema": {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}}


# name -> (what Claude sees, the function that runs)
TOOLBOX = {
    "search_web": (define("search_web",
                          "Search web pages by keywords. Returns up to 3 pages with title, publisher, url, publication date and "
                          "text. An empty list means nothing matched. For a city's own PDF files use read_document.",
                          query={"type": "string", "description": "2-6 keywords, e.g. 'reflective roofs indoor temperature'"}),
                   search_web),
    "read_document": (define("read_document",
                             "Read one city document by file name: rivermouth-heat-plan.pdf (costs, ambulance calls) or "
                             "eastvale-budget.pdf (cost of trees and roofs). It can't search the web.",
                             name={"type": "string", "description": "Exact file name"}),
                      read_document),
}

# ---------------------------------------------------------------------------
# Subagents. The same three fields the Agent SDK's AgentDefinition has: description (when the coordinator
# should use it), prompt (its system prompt) and tools (all it can use). See agent_sdk_team.py.
# ---------------------------------------------------------------------------
SUBAGENTS = {
    "web-search": {
        "description": "Finds published evidence on the web. Give it one subtopic and what to report.",
        "prompt": "You research one subtopic with search_web. Report only what the pages say. For every number give "
                  "the url, the publication date and how it was measured. If you find nothing, say so.",
        "tools": ["search_web"]},
    "document-analysis": {
        "description": "Reads the cities' own PDF documents: costs, plans, ambulance calls.",
        "prompt": "You answer from documents you open with read_document. Quote numbers exactly, with the document's "
                  "url and publication date.",
        "tools": ["read_document"]},
    "synthesis": {
        "description": "Combines findings into conclusions. It can't search: give it every finding in full.",
        "prompt": "You combine the findings in your prompt. Use nothing else. Keep the source of every claim. "
                  "When sources disagree, keep both values and say how they were measured.",
        "tools": []},
    "report-writer": {
        "description": "Turns a finished synthesis into a short report for city staff.",
        "prompt": "You write short, plain reports for city staff from the points in your prompt. Add no new facts.",
        "tools": []},
}


def agent_tool(*names: str, **extra: dict) -> dict:
    """The tool a coordinator delegates with. The Agent SDK has it built in, as Agent (called Task on the exam)."""
    who = " ".join(f"{n}: {SUBAGENTS[n]['description']}" for n in names)
    return define("Agent",
                  "Start a subagent. It sees ONLY the prompt you write here, not this conversation, and returns one "
                  "final message. Independent subagents can be started in the same reply. Available: " + who,
                  subagent_type={"type": "string", "enum": list(names)},
                  description={"type": "string", "description": "3-5 words, for the log"},
                  prompt={"type": "string", "description": "The whole task: goal, known facts, what to return"}, **extra)


# ---------------------------------------------------------------------------
# The loop that runs one subagent
# ---------------------------------------------------------------------------
class AgentStopped(Exception):
    """The subagent ended without an answer: max_tokens, refusal, schema_enforcement_failed or too many rounds."""


def json_format(**props: dict) -> dict:
    """Structured output: the reply is JSON that matches this schema."""
    return {"format": {"type": "json_schema", "schema": obj(**props)}}


def obj(**props: dict) -> dict:
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


def run_tool(spec: dict, block, toolbox: dict) -> dict:
    """Run one call, if the tool is on this agent's list. A failure becomes a result Claude can read."""
    try:
        if block.name not in spec["tools"]:
            raise ToolError(errorCategory="permission", isRetryable=False, message=f"{block.name} is not available to this agent")
        output, failed = toolbox[block.name][1](**block.input), False
    except ToolError as exc:
        output, failed = exc.info, True
    return {"type": "tool_result", "tool_use_id": block.id, "is_error": failed,
            "content": json.dumps(output, ensure_ascii=False)}


def run_agent(client, spec: dict, prompt: str, output: dict | None = None, toolbox: dict = TOOLBOX, on_call=None):
    """Run one subagent in its own conversation and return its last message (parsed, when `output` is a JSON format).
    on_call(block, result) lets a page print or record each tool call."""
    messages = [{"role": "user", "content": prompt}]  # a fresh history: this is the isolation
    request = {"model": MODEL, "max_tokens": 16000, "system": spec["prompt"]}
    if spec["tools"]:
        request["tools"] = [toolbox[name][0] for name in spec["tools"]]
    if output:
        request["output_config"] = output
    for _ in range(MAX_ROUNDS):
        response = client.messages.create(**request, messages=messages)
        messages.append({"role": "assistant", "content": response.content})
        if response.stop_reason == "end_turn":
            texts = [b.text for b in response.content if b.type == "text"]
            return json.loads(texts[-1]) if output else "".join(texts)  # the JSON is in the last text block
        if response.stop_reason != "tool_use":
            raise AgentStopped(response.stop_reason)
        results = []
        for block in response.content:
            if block.type == "tool_use":
                results.append(run_tool(spec, block, toolbox))
                if on_call:
                    on_call(block, results[-1])
        messages.append({"role": "user", "content": results})
    raise AgentStopped("round limit")
