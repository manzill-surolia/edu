"""For coordinator/research.py and the tests: the question, and a stand-in for Claude, so the project runs without a key.

It is not Claude, and it says nothing about how well Claude decides. It plays four parts:

  a research subagent   makes the search its task names, then repeats the sentences of the documents it really got
  the coordinator       COORDINATOR, one reply after the other
  synthesis             puts together what the program really sent to it
  the old synthesis     writes that there are no rules, because that is what empty lists look like"""

from __future__ import annotations

import json
import re

from claude_env import reply, text, tool_use

QUESTION = "What do regulators ask of a clinical trial that keeps its records on a blockchain?"
LATER = ("guidance", 2022, "G-22")  # section, year and id of a document that somebody finds after the report is out


def start(section: str):
    return tool_use(f"start-{section}", "Agent", {
        "subagent_type": "document-analysis", "section": section,
        "prompt": f"Section {section}. Search the register, 2020-2024."})


def decide(call: str, section: str, action: str, source: str = "", first: int = 0, last: int = 0):
    where = {"source": source, "first_year": first, "last_year": last} if source else None
    return tool_use(call, "handle_subagent_error",
                    {"subagent_id": section, "recovery_action": action, "recovery_parameters": where})


COORDINATOR = [
    reply("tool_use", start("guidance"), start("payments"), start("inspections")),
    # The second decision is a mistake: the key has expired, so the register says no again.
    reply("tool_use", decide("d1", "guidance", "retry_with_modification", "register", 2023, 2024),
          decide("d2", "inspections", "retry_with_modification", "register", 2023, 2024)),
    reply("tool_use", decide("d3", "inspections", "use_alternative_source", "portal", 2020, 2024)),
    reply("tool_use", decide("d4", "guidance", "proceed_with_partial"), decide("d5", "inspections", "escalate")),
    reply("end_turn", text("Every section is done or decided.")),
]


def scripted_claude(**request):
    """One reply. The system prompt and the tools say which part to play."""
    messages, tools = request["messages"], [tool["name"] for tool in request.get("tools", [])]
    if "Agent" in tools:
        return COORDINATOR[sum(message["role"] == "assistant" for message in messages)]
    if tools:
        return subagent(messages)
    if "output_config" in request:
        given = json.loads(messages[0]["content"].split("\n\n", 1)[1])
        return reply("end_turn", text(json.dumps({name: section_text(data) for name, data in given.items()})))
    return reply("end_turn", text("There are no rules for blockchain in clinical trials, and no inspections of them."))


def subagent(messages: list[dict]):
    if len(messages) == 1:
        task = r"Search the (\w+), (?:all years|(\d{4})(?:-(\d{4}))?)"
        source, first, last = re.search(task, messages[0]["content"]).groups()
        where = {"source": source, "first_year": int(first or 2020), "last_year": int(last or first or 2024)}
        return reply("tool_use", tool_use("s1", "search_documents", where))
    documents = json.loads(messages[-1]["content"][0]["content"])["documents"]
    return reply("end_turn", text(" ".join(f"{d['text'][:-1]} ({d['id']})." for d in documents) or "No documents found."))


def section_text(data: dict) -> str:
    if data["findings"]:
        return " ".join(data["findings"])
    return "The years below could not be read." if data["years_not_reached"] else "The register was searched: nothing was published."


SCRIPT = [scripted_claude] * 40  # more replies than the program needs
