"""
The team: three agents, what each is for, and its short list of tools.

  job      the agent's system prompt: what the job is.
           When a tool fits is in the tool's own description.
  tools    the names of the tools this agent gets, and no others

In the Agent SDK: AgentDefinition(description=..., prompt=job, tools=[...]).
  - A definition without `tools` gets every tool a subagent can have.
  - So the list is worth writing down for each of them.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from descriptions.contracts import TOOLS as DESK_TOOLS
from roles.team_tools import RECORD_EVENT, WRITER_TOOLS

TOOLBOX = {tool["name"]: tool for tool in [*DESK_TOOLS, RECORD_EVENT, *WRITER_TOOLS]}


@dataclass(frozen=True)
class Role:
    name: str
    job: str
    tools: tuple[str, ...]


# Step 2: Scoped tool access: give each agent only the tools needed for their role.
#
#   The researcher finds out what happened at an event, the claims checker says what the policy pays for each claim, and the writer turns their findings into a report. A tool that is never sent can't be chosen, so restricting each subagent's tool set is the surest way of preventing cross-specialization misuse: the prompt doesn't have to forbid anything, and every call has less to choose from.
#
#   Good practice: Send each subagent only the tools its role needs, because Claude can't call a tool it was never given, so no prompt has to forbid it.
#   Bad practice: Giving every agent the full list and writing "don't search" in its prompt: the tools are still there, and an agent may use them anyway.
#
#   So each Role has a job, its system prompt, and one short tuple of tool names, four for the researcher, two for the claims checker and three for the writer, and tools_for(role) sends only those.
TEAM = {role.name: role for role in [
    # The researcher: record_event and the three look-ups, to find out what happened and where it is written.
    Role("researcher", """You are the researcher of a small team at Larkway Travel Insurance. You find out what happened at an \
event: a strike, a storm, a late flight. Answer in short lines, one fact per line, and end each line with its source in square \
brackets, such as [DOC-35] or a web address. Write figures exactly as the source does. Say what you could not find.""",
         ("record_event", "retrieve_external_url", "retrieve_internal_document", "query_document_index")),
    # The claims checker: verify_claim_against_policy and extract_coverage_terms, and nothing that opens a page.
    Role("claims checker", """You are the claims checker of a small team at Larkway Travel Insurance. You say for each claim you \
are given if our policy covers it, and how much can be paid. Answer in short lines, one claim per line, and end each line with \
the claim number in square brackets, such as [TC-125]. Take every amount from a tool's result.""",
         ("verify_claim_against_policy", "extract_coverage_terms")),
    # The writer: verify_fact, ask_coordinator and file_report; no look-up, so it can't do the research again.
    Role("writer", """You are the writer of a small team at Larkway Travel Insurance. From the findings of your colleagues you make \
a short report for the claims team: one fact per line, and at the end of each line its source in square brackets, as in the \
findings. Figures must be right, because money is paid by them: check each one first, and write it as its source does. Add no \
totals of your own. When the report is in the folder, end with one short sentence.""",
         ("verify_fact", "ask_coordinator", "file_report")),
]}


def fitted(tool: dict, names) -> dict:
    """The tool as an agent with this list should read it.

    NOT FOR may only send to tools that this agent has.
      - The texts were written for the full set.
      - A shorter list leaves some of them pointing at nothing.
    """
    lines = []
    for line in tool["description"].splitlines():
        if line.startswith("NOT FOR: "):
            rules = re.split(r"(?<=\.) (?=[A-Z])", line.removeprefix("NOT FOR: "))
            kept = [rule for rule in rules if set(re.findall(r"\buse (\w+)", rule)) <= set(names)]
            line = "NOT FOR: " + (" ".join(kept) or "anything else. Then say in your answer what is still open.")
        lines.append(line)
    return tool | {"description": "\n".join(lines)}


def tools_for(role: Role) -> list[dict]:
    return [fitted(TOOLBOX[name], role.tools) for name in role.tools]
