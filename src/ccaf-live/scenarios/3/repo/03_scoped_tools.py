"""
S3.3 · Each subagent gets its own tools, and synthesis gets one narrow check
Scenario 3 · Multi-Agent Research System

WHAT THE EXAM TESTS
  - Give a subagent only the tools its role needs. With tools from another role it tends to use them, such as a
    synthesis agent that starts searching the web.
  - When a role often needs one small thing from another role, give it a narrow tool for that. Here synthesis
    gets verify_fact: check one value in a source we already have. Anything bigger goes back to the coordinator.
  - In the Agent SDK the list is AgentDefinition.tools. allowedTools only pre-approves calls; it restricts nothing.

EXAM TRAP
  Two tempting fixes for slow fact checks: give synthesis the full web search, or send every check through the
  coordinator. The first breaks its role; the second makes every small check wait for two more agents.

RUN
  python 03_scoped_tools.py          scripted replies, no key needed
  python 03_scoped_tools.py --live   real Claude, with the key in your .env file
"""

from __future__ import annotations

import json
from types import SimpleNamespace

from claude_env import get_client, reply, text, tool_use
from team import SUBAGENTS, TOOLBOX, AgentStopped, ToolError, define, json_format, run_agent, run_tool, show, source_at


def verify_fact(url: str, value: str) -> dict:
    # Step 1: The narrow tool. It opens one source that is already in the findings and looks for one value.
    # It has no query field, so it can't be used to go looking for something new.
    source = source_at(url)
    if source is None:
        raise ToolError(errorCategory="validation", isRetryable=False, message=f"{url} is not one of our sources")
    return {"found": value in source["text"], "source_text": source["text"], "published": source["published"]}


VERIFY = define("verify_fact",
                "Check one value in a source that is already in your findings, before you use it. Returns whether the exact "
                "value appears, and the source's text so you can check what it refers to. It can't find new sources: put "
                "anything that needs new research in open_questions.",
                url={"type": "string", "description": "The finding's url"},
                value={"type": "string", "description": "The value as written, e.g. '1.6 °C' or '$900'"})
TOOLS = {**TOOLBOX, "verify_fact": (VERIFY, verify_fact)}

# Step 2: One list per role. A tool that is not on the list is never sent to that subagent, so Claude
# doesn't know it exists; run_tool in team.py also refuses it, in case a call arrives anyway.
TEAM = {name: dict(spec) for name, spec in SUBAGENTS.items()}
TEAM["synthesis"]["tools"] = ["verify_fact"]
TEAM["synthesis"]["prompt"] += " Check every number with verify_fact first, and correct it if the source says otherwise."

DRAFT = json_format(draft={"type": "string", "description": "Conclusions, 2-4 sentences, with urls"},
                    open_questions={"type": "array", "items": {"type": "string"},
                                    "description": "What the findings can't answer and needs new research. Empty if nothing."})

# The third number is wrong on purpose (the plan says 298): a copying mistake synthesis should catch.
FINDINGS = [
    {"claim": "Streets with 40% tree cover were 1.6 °C cooler", "url": "https://example.org/street-trees-afternoon"},
    {"claim": "Reflective roofs made top floors 2.1 °C cooler", "url": "https://example.org/cool-roofs-eastvale"},
    {"claim": "Ambulance calls fell from 412 to 289", "url": "https://example.org/docs/rivermouth-heat-plan.pdf"},
]


def main(client) -> None:
    print(f"[1] verify_fact takes only: {', '.join(VERIFY['input_schema']['properties'])}")
    for name, spec in TEAM.items():
        print(f"[2] {name}: {', '.join(spec['tools']) or 'no tools'}")
    stray = SimpleNamespace(id="x", name="search_web", input={"query": "tree cooling"})
    refused = json.loads(run_tool(TEAM["synthesis"], stray, TOOLS)["content"])
    print(f"[2] if synthesis asked for search_web: {refused['message']}")

    # Step 3: Synthesis checks its own numbers, without leaving its loop and without the coordinator.
    checks = []

    def on_call(block, result):
        answer = json.loads(result["content"])
        checks.append(block.id)
        outcome = answer["message"] if result["is_error"] else "found" if answer["found"] else "NOT in the source"
        print(f"[3]   verify_fact {block.input['value']}: {outcome}")

    prompt = ("Which measures work, and do older residents get help? Check the numbers, then conclude.\n"
              f"<findings>{json.dumps(FINDINGS, ensure_ascii=False)}</findings>")
    result = run_agent(client, TEAM["synthesis"], prompt, DRAFT, TOOLS, on_call)

    # Step 4: What a quick check can't settle comes back as a question, in a field of its own. Synthesis
    # doesn't guess, and the coordinator doesn't have to spot the question inside a paragraph.
    show(f"[4] draft: {result['draft']}")
    print(f"[4] open questions: {len(result['open_questions'])}")

    # Step 5: New research goes through the coordinator (here: this code) to the subagent whose job it is.
    for question in result["open_questions"]:
        answer = run_agent(client, TEAM["web-search"], question, None, TOOLS)
        print(f"[5] to web-search: {question}")
        show(f"    -> {answer}")
    trips = len(result["open_questions"])
    print(f"[5] trips through the coordinator: {trips}; with every check sent that way: {trips + len(checks)}")


HEAT_PLAN = "https://example.org/docs/rivermouth-heat-plan.pdf"
SCRIPT = [
    reply("tool_use", tool_use("v1", "verify_fact", {"url": FINDINGS[0]["url"], "value": "1.6 °C"}),
          tool_use("v2", "verify_fact", {"url": FINDINGS[1]["url"], "value": "2.1 °C"}),
          tool_use("v3", "verify_fact", {"url": HEAT_PLAN, "value": "289"})),
    reply("tool_use", tool_use("v4", "verify_fact", {"url": HEAT_PLAN, "value": "298"})),
    reply("end_turn", text(json.dumps({
        "draft": "Trees cool streets (1.6 °C) and reflective roofs cool top floors (2.1 °C). Heat-related ambulance calls fell "
                 "from 412 in 2022 to 298 in 2024 (corrected: the finding said 289).",
        "open_questions": ["Do residents over 70 know where their nearest cooling centre is?"]}))),
    reply("tool_use", tool_use("w1", "search_web", {"query": "cooling centres older residents survey"})),
    reply("end_turn", text("31% of 900 residents over 70 knew (https://example.com/cooling-centres-survey, 2025-08-05).")),
]

if __name__ == "__main__":
    try:
        main(get_client(SCRIPT))
    except AgentStopped as exc:
        print(f"[stopped early: {exc}]")
