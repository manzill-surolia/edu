"""
S3.2 · Cover the whole question, then research it in parallel
Scenario 3 · Multi-Agent Research System

WHAT THE EXAM TESTS
  - A broad question needs subtopics that cover all of it. If the coordinator only thinks of trees, every
    subagent can succeed and the report still misses roofs, people and cost.
  - Each subagent gets a different slice, so they don't repeat each other's searches.
  - Several Agent calls (the exam says Task calls) in ONE reply run side by side. One call per turn runs them in a row.

EXAM TRAP
  Blaming the search or synthesis subagent when a report misses whole areas. They did what they were told.
  Look at the coordinator's list of subtopics first.

RUN
  python 02_plan_and_spawn.py          scripted replies and simulated times, no key needed
  python 02_plan_and_spawn.py --live   real Claude, real threads, measured times
"""

from __future__ import annotations

import time

from claude_env import LIVE, MODEL, get_client, reply, text, tool_use
from team import MAX_ROUNDS, QUESTION, SUBAGENTS, AgentStopped, agent_tool, run_agent, show

AREAS = {"greenery": "trees and parks", "buildings": "roofs and homes", "streets": "pavement and shade",
         "people": "older residents, cooling centres", "cost": "what the measures cost"}
SYSTEM = "You coordinate a research team. Delegate with the Agent tool. Give each subagent one subtopic that no other subagent has."
# The Agent tool plus one extra field: which area the subtopic belongs to. That makes coverage something code can check.
AGENT = agent_tool("web-search", "document-analysis", area={"type": "string", "enum": list(AREAS)})
SIMULATED_SECONDS = {"greenery": 38, "buildings": 31, "streets": 45, "people": 27, "cost": 19}  # offline run only


def research(client, call) -> dict:
    """One subagent, start to finish. A subagent that stops early reports that; it doesn't sink the others."""
    start = time.perf_counter()
    try:
        answer, failed = run_agent(client, SUBAGENTS[call.input["subagent_type"]], call.input["prompt"]), False
    except AgentStopped as exc:
        answer, failed = f"This subagent stopped early ({exc}). Its subtopic is not covered.", True
    seconds = time.perf_counter() - start if LIVE else SIMULATED_SECONDS[call.input["area"]]
    result = {"type": "tool_result", "tool_use_id": call.id, "content": answer, "is_error": failed}
    return {"area": call.input["area"], "seconds": seconds, "result": result}


def run_all(client, calls: list) -> list[dict]:
    # Step 4: Run every call from the reply at the same time. The browser has no threads, so the scripted
    # run takes them one by one and uses the simulated times; --live really runs them side by side.
    if not LIVE:
        return [research(client, call) for call in calls]
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=8) as pool:
        return list(pool.map(lambda call: research(client, call), calls))


def run_coordinator(client) -> str:
    # Step 1: Ask for subtopics across the whole question, all in one reply, each with its own slice.
    areas = "; ".join(f"{name} ({about})" for name, about in AREAS.items())
    messages = [{"role": "user", "content": f"{QUESTION}\nCover every area: {areas}. Start all the subagents in one reply."}]
    print(f"[1] question: {QUESTION}\n    areas to cover: {', '.join(AREAS)}")
    covered: set[str] = set()

    for _ in range(MAX_ROUNDS):
        response = client.messages.create(model=MODEL, max_tokens=16000, system=SYSTEM, tools=[AGENT], messages=messages)
        messages.append({"role": "assistant", "content": response.content})
        if response.stop_reason != "tool_use":
            break
        calls = [block for block in response.content if block.type == "tool_use"]
        print(f"[2] the reply has {len(calls)} Agent calls: " + ", ".join(c.input["area"] for c in calls))

        # Step 2: Check the plan before paying for it. If an area has no subtopic, nothing runs; every call
        # gets an error result that says what is missing, so Claude can send a complete set.
        missing = [area for area in AREAS if area not in covered | {c.input["area"] for c in calls}]
        if missing:
            note = f"Not started: no subtopic covers {', '.join(missing)}. Send these calls again together with the missing ones, in one reply."
            messages.append({"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": c.id, "content": note, "is_error": True} for c in calls]})
            print(f"[2]   held back, no subtopic for: {', '.join(missing)}")
            continue

        # Step 3: The set is complete, so all of these calls are independent work that can start now.
        for call in calls:
            print(f"[3]   {call.input['area']}: {call.input['subagent_type']}, {call.input['description']}")
        done = run_all(client, calls)
        covered |= {d["area"] for d in done if not d["result"]["is_error"]}  # a subagent that stopped early covered nothing
        in_a_row, at_once = sum(d["seconds"] for d in done), max(d["seconds"] for d in done)
        clock = "measured" if LIVE else "simulated clock"
        print(f"[4]   {clock}: {in_a_row:.0f} s in a row, {at_once:.0f} s side by side (the slowest one)")

        # Step 5: Return all the results in one user message, one per call, matched by id.
        messages.append({"role": "user", "content": [d["result"] for d in done]})
        print(f"[5]   {len(done)} results sent back in 1 message")

    # Step 6: The coordinator answers from the subagents' findings. Nothing forces Claude to delegate, so code
    # compares the finished areas with the list and says which ones the answer has no research behind.
    if response.stop_reason != "end_turn":
        print(f"[stopped early: {response.stop_reason}]")
        return ""
    answer = "".join(block.text for block in response.content if block.type == "text")
    show(f"[6] answer: {answer}")
    not_researched = [area for area in AREAS if area not in covered]
    print(f"[6] areas without research: {', '.join(not_researched) or 'none'}")
    return answer


def agent(block_id: str, area: str, description: str, prompt: str, who: str = "web-search"):
    return tool_use(block_id, "Agent", {"subagent_type": who, "description": description, "prompt": prompt, "area": area})


def worker(tool: str, tool_input: dict, answer: str) -> list:
    """A scripted subagent: one tool call, then its findings."""
    return [reply("tool_use", tool_use("s1", tool, tool_input)), reply("end_turn", text(answer))]


# Scripted Claude. The first plan is the classic mistake: three subtopics, all about greenery.
SCRIPT = [
    reply("tool_use",
          agent("p1", "greenery", "Street trees", "Find how much street trees cool the air."),
          agent("p2", "greenery", "City parks", "Find how much parks cool the streets around them."),
          agent("p3", "greenery", "Tree species", "Find which tree species give the most shade.")),
    reply("tool_use",
          agent("a1", "greenery", "Trees and air temperature", "Find how much street trees cool the air. Report number, method, url, date."),
          agent("a2", "buildings", "Reflective roofs", "Find what reflective roofs change indoors and outdoors. Report number, method, url, date."),
          agent("a3", "streets", "Pavement and shade sails", "Compare pale pavement and shade sails. Report number, method, url, date."),
          agent("a4", "people", "Cooling centres", "Find who knows about and uses cooling centres. Report number, method, url, date."),
          agent("a5", "cost", "Cost of roofs and trees", "Read eastvale-budget.pdf. Report the cost of trees and of roof painting, with url and date.",
                "document-analysis")),
    *worker("search_web", {"query": "street trees air temperature"},
            "40% tree cover: 1.6 °C cooler streets at 14:00 (https://example.org/street-trees-afternoon, 2025-06-12)."),
    *worker("search_web", {"query": "reflective roofs indoor temperature"},
            "2.1 °C cooler top floors, no change in the street (https://example.org/cool-roofs-eastvale, 2024-10-20)."),
    *worker("search_web", {"query": "pale pavement shade sails"},
            "Shade sails: air 0.4 °C cooler. Pale pavement reflects heat onto people (https://example.org/pale-pavement, 2024-11-08)."),
    *worker("search_web", {"query": "cooling centres residents survey"},
            "31% of residents over 70 knew their nearest centre (https://example.com/cooling-centres-survey, 2025-08-05)."),
    *worker("read_document", {"name": "eastvale-budget.pdf"},
            "Tree: $900 to plant, $45 a year to water. Roof paint: $14 per square metre "
            "(https://example.org/docs/eastvale-budget.pdf, 2025-01-15)."),
    reply("end_turn", text("Street trees cooled streets most (1.6 °C), reflective roofs cooled homes most (2.1 °C indoors). Shade sails "
                           "cooled the air by 0.4 °C. Only 31% of older residents knew where a cooling centre was, so tell people as well. "
                           "Costs: $900 per tree, $14 per square metre of roof.")),
]

if __name__ == "__main__":
    run_coordinator(get_client(SCRIPT))
