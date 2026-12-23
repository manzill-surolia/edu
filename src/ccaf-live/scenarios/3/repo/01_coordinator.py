"""
S3.1 · Coordinator and subagents: nothing is shared by itself
Scenario 3 · Multi-Agent Research System

WHAT THE EXAM TESTS
  - Hub and spoke: the coordinator delegates, collects and answers. Subagents never talk to each other.
  - A subagent starts with an empty conversation. All it knows is its system prompt and the prompt the
    coordinator wrote, so findings for the synthesis subagent must be IN that prompt.
  - Exam answer: a coordinator can only start subagents if its allowedTools includes "Task".
    Today: the tool is named "Agent" ("Task" still works as an alias), and allowedTools pre-approves it.
  - One exception today: a subagent of type "fork" does copy the conversation. The others start empty; in the
    Agent SDK they can also load the project's CLAUDE.md.

EXAM TRAP
  "The synthesis subagent can see what the others found." It can't. If the coordinator doesn't pass the
  findings on, synthesis has nothing to work with and may fill the hole from memory.

RUN
  python 01_coordinator.py          scripted replies, no key needed
  python 01_coordinator.py --live   real Claude, with the key in your .env file
  (the same team on the Agent SDK: agent_sdk_team.py)
"""

from __future__ import annotations

import re

from claude_env import MODEL, get_client, reply, text, tool_use
from team import MAX_ROUNDS, SUBAGENTS, TOOLBOX, agent_tool, run_tool, show

SYSTEM = ("You coordinate a research team. Delegate the research with the Agent tool; don't answer from memory. "
          "A subagent sees only the prompt you write, so include every fact it needs. Give the synthesis subagent the "
          "other subagents' findings in full, with their urls and dates. Then answer the user briefly, with urls.")
BUDGET = "$2 million"
# With --live Claude words the prompts itself, so accept $2M, 2 million dollars and $2,000,000 too (but not $1.2 million).
MENTIONS_BUDGET = re.compile(r"\$\s?2(\.0+)?\s?(m|mn|million)\b|(?<![\d.,])2(\.0+)?[\s-]million\b|(?<![\d.,])2,000,000\b", re.I)
REQUEST = f"How should Rivermouth cut summer heat? We can spend {BUDGET} a year. Check the evidence and our heat plan."


def run_coordinator(client, request: str) -> str:
    # Step 1: The coordinator has one tool, Agent. It can't search, so it has to delegate.
    messages = [{"role": "user", "content": request}]
    tools = [agent_tool("web-search", "document-analysis", "synthesis")]
    show(f"[1] user: {request}")
    print(f"    coordinator's tools: {[t['name'] for t in tools]}")

    for _ in range(MAX_ROUNDS):
        response = client.messages.create(model=MODEL, max_tokens=16000, system=SYSTEM, tools=tools, messages=messages)
        messages.append({"role": "assistant", "content": response.content})
        if response.stop_reason != "tool_use":
            break

        # Step 2: Each Agent call names a subagent and carries the full prompt written for it.
        # Its answer comes back to the coordinator as an ordinary tool result.
        results = []
        for block in (b for b in response.content if b.type == "tool_use"):
            print(f"[2] coordinator ({len(messages)} messages) calls Agent: {block.input['description']}")
            answer = run_subagent(client, block.input["subagent_type"], block.input["prompt"])
            results.append({"type": "tool_result", "tool_use_id": block.id, "content": answer})
        messages.append({"role": "user", "content": results})

    # Step 6: The coordinator writes the answer from the summaries it was sent.
    if response.stop_reason != "end_turn":
        print(f"[stopped early: {response.stop_reason}]")
        return ""
    answer = "".join(block.text for block in response.content if block.type == "text")
    show(f"[6] answer: {answer}")
    if len(messages) == 2:  # request, answer: nothing in between
        print("[6] WARNING: no subagent was started, so nothing in this answer was researched")
    return answer


def run_subagent(client, agent_type: str, prompt: str) -> str:
    # Step 3: A new list with one message. The coordinator's history is not in it, so a fact such as the
    # budget is known here only if the coordinator wrote it into the prompt.
    messages = [{"role": "user", "content": prompt}]
    print(f"[3]   {agent_type}: starts with 1 message; knows the budget: {'yes' if MENTIONS_BUDGET.search(prompt) else 'no'}")

    # Step 4: The subagent works in its own loop, with its own system prompt and its own tools.
    spec = SUBAGENTS[agent_type]
    tools = {"tools": [TOOLBOX[name][0] for name in spec["tools"]]} if spec["tools"] else {}
    for _ in range(MAX_ROUNDS):
        response = client.messages.create(model=MODEL, max_tokens=16000, system=spec["prompt"], messages=messages, **tools)
        messages.append({"role": "assistant", "content": response.content})
        if response.stop_reason != "tool_use":
            break
        calls = [block for block in response.content if block.type == "tool_use"]
        messages.append({"role": "user", "content": [run_tool(spec, block, TOOLBOX) for block in calls]})
        for block in calls:
            print(f"[4]     uses {block.name} {list(block.input.values())}")
    if not tools:
        print("[4]     has no tools: works only from its prompt")

    # Step 5: Only the last message goes back. The pages it read stay here and are dropped, which keeps
    # the coordinator's context small.
    if response.stop_reason != "end_turn":
        return f"This subagent stopped early ({response.stop_reason}). Treat its topic as not covered."
    final = "".join(block.text for block in response.content if block.type == "text")
    print(f"[5]     returns 1 message of {len(final)} characters; its other {len(messages) - 1} stay behind")
    return final


# Scripted Claude. Note the synthesis prompt: the findings and the budget are written out in it.
TREES = ("Streets with 40% tree cover were 1.6 °C cooler at 14:00 in July 2024, sensors at 2 m "
         "(https://example.org/street-trees-afternoon, 2025-06-12). Reflective roofs: 2.1 °C cooler indoors on the top "
         "floor, no measurable change in the street (https://example.org/cool-roofs-eastvale, 2024-10-20).")
PLAN = ("The plan costs $1.8 million a year, $1.1 million of it for street trees "
        "(https://example.org/docs/rivermouth-heat-plan.pdf, 2025-02-10).")
SCRIPT = [
    reply("tool_use", text("I'll look at the evidence and at your plan."),
          tool_use("a1", "Agent", {"subagent_type": "web-search", "description": "Evidence on trees and roofs",
                                   "prompt": "Find measured cooling from street trees and from reflective roofs in cities. For each "
                                             "number give how it was measured, the url and the publication date."}),
          tool_use("a2", "Agent", {"subagent_type": "document-analysis", "description": "Cost of the heat plan",
                                   "prompt": "Read rivermouth-heat-plan.pdf. What does the plan cost a year, and on what? Give "
                                             "exact numbers with the document's url and date."})),
    reply("tool_use", tool_use("w1", "search_web", {"query": "street trees reflective roofs temperature"})),
    reply("end_turn", text(TREES)),
    reply("tool_use", tool_use("d1", "read_document", {"name": "rivermouth-heat-plan.pdf"})),
    reply("end_turn", text(PLAN)),
    reply("tool_use",
          tool_use("a3", "Agent", {"subagent_type": "synthesis", "description": "Weigh the options",
                                   "prompt": f"Which options fit a city budget of {BUDGET} a year? Keep every url and date.\n"
                                             f"<findings>\n{TREES}\n{PLAN}\n</findings>"})),
    reply("end_turn", text("Trees cool the street, roofs cool homes. The current plan leaves $0.2 million of the $2 million, which "
                           "could go to roofs. Sources as given in the findings.")),
    reply("end_turn", text("Keep the street trees (1.6 °C cooler streets, https://example.org/street-trees-afternoon) and put the "
                           "unspent $0.2 million into reflective roofs for top-floor homes (2.1 °C cooler indoors, "
                           "https://example.org/cool-roofs-eastvale). Your plan now costs $1.8 million "
                           "(https://example.org/docs/rivermouth-heat-plan.pdf).")),
]

if __name__ == "__main__":
    run_coordinator(get_client(SCRIPT), REQUEST)
