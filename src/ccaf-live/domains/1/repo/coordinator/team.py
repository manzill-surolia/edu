"""
The three subagents: what each is for, what it can use, and its run.

The coordinator reads `description` to decide if a claim needs one.
  - The subagent reads only its `prompt` and its brief.
  - Each has the tools of its own job only.
Partitioning research scope across subagents to minimize duplication:
each one owns its own source types, so no two read the same thing.
  - incident-search: the incident archive.
  - policy-analysis: the policy and the building file.
  - synthesis: no source, only the findings it is given.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from loop.agent_loop import run_agent
from tools.claim_tools import ok, read_result
from tools.risk_tools import SUBAGENT_TOOLS, failure


@dataclass(frozen=True)
class Subagent:
    name: str
    description: str  # for the coordinator: when to use it, and when not
    prompt: str  # its own system prompt
    tools: tuple[str, ...]
    if_it_fails: str  # for the coordinator: what is still possible without it


RULES = " Work on the claim in your message and on nothing else. Your last message is all that is read, so put the findings in it."

# The three subagents, each with its own source types and only its own tools, so no two read the same thing.
# Read by RiskDesk in coordinator/risk_desk.py: coordinator_tools(TEAM), then TEAM[subagent] in start().
# In the Agent SDK: agents={name: AgentDefinition(description, prompt, tools)} in ClaudeAgentOptions.
TEAM = {who.name: who for who in [
    Subagent("incident-search",
             "finds incidents like this one in the same area. For an unusual claim. Skip it for a routine one: the search is "
             "slow and tells nothing new about a burst pipe.",
             "You search the incident archive for an insurer's risk desk. Report each incident that says something about the "
             "claim, with its number, source and date. If a search fails, say so; never write that nothing was found." + RULES,
             ("search_incidents",),
             "A report from the policy alone is possible. It will say that the incidents are missing."),
    Subagent("policy-analysis",
             "reads what the policy covers and which clause could limit it. For every claim.",
             "You read policies for an insurer's risk desk. Say whether the damage is covered, up to which amount, and which "
             "clause decides it. Quote the clause's number. If the question needs a fact about the building, look it up." + RULES,
             ("read_policy", "read_building"),
             "Without the policy there is nothing to rate. Give the claim to a person."),
    Subagent("synthesis",
             "rates the risk from the findings and files the report. Start it last, for every claim. It searches nothing. If "
             "its report names a gap, ask the right subagent that one question, then start synthesis once more.",
             "You write the risk report of one insurance claim from the findings you are given: low, medium or high. Use only "
             "those findings. A part that is marked as not started or failed is unknown, which is not the same as nothing "
             "found. If a clause depends on a fact that no finding gives, name it as a gap. File the report with "
             "write_report, then say in one sentence what you rated and why." + RULES,
             ("write_report",),
             "Start it once more. If it fails again, give the claim to a person."),
]}


def run_subagent(client, who: Subagent, brief: str, call_tool, toolbox: dict = SUBAGENT_TOOLS) -> tuple[dict, list[str]]:
    """Run one subagent on its brief.

    Returns the tool result for the coordinator, and the tools it used.
    `toolbox` holds the tool definitions that who.tools names.
    """
    worked: list[dict] = []
    failed: dict[str, dict] = {}  # call -> its last error, until the same call works

    def watched(name: str, args: dict) -> dict:
        result = call_tool(name, args)
        data, call = read_result(result["content"]), name + json.dumps(args, sort_keys=True)
        if result["isError"]:
            failed[call] = data | {"attempts": failed.get(call, {}).get("attempts", 0) + 1}
        else:
            failed.pop(call, None)
            worked.append(data)
        return result

    # Step 4: Run each subagent with isolated context: a loop of its own, with no shared history.
    #
    #   A subagent is a fresh conversation. It does not inherit the coordinator's conversation history automatically: all that policy-analysis knows about CL-303 is the brief it was sent. It works the other way too: the policy text it reads stays in its own run, and only its last message goes back, so the coordinator's history stays short.
    #
    #   Good practice: treat every subagent as a fresh conversation: it knows only its brief and its system prompt, and only its last message comes back to you.
    #   Bad practice: assuming a subagent saw the coordinator's conversation and writing "check the claim we discussed": it can't know which one, so it guesses.
    #
    #   So each subagent is run_agent() of loop/agent_loop.py again, with the brief as its first message, its own prompt and only its own tools: run_subagent(client, who, brief, call_tool, toolbox) runs it.
    # run_agent(client, brief, system, tools, call_tool) starts a new history from the brief; watched(name, args) notes each call's result.
    run = run_agent(client, brief, system=who.prompt, tools=[toolbox[t] for t in who.tools], call_tool=watched)

    # Step 6: Give the coordinator consistent error handling: a source that never answered comes back as an error.
    #
    #   When the incident archive doesn't answer, a subagent might say so, or might write "no incidents found", which reads like a clean result. If every subagent told failures in its own words, the coordinator couldn't tell a failed search from an empty one. Routing all subagent communication through the coordinator only helps if what arrives there always has the same shape.
    #
    #   Good practice: build each subagent failure in code from the tool's own error, in one fixed shape (kind, query, tries, partial results), so the coordinator can decide.
    #   Bad practice: letting each subagent report failures in its own words: a search that never ran can come back as "no incidents found", which reads like a clean result.
    #
    #   So code, not the subagent, writes the error from the tool's own failed result: its kind, the query tried, the tries, what was found anyway and what is still possible. run_subagent(client, who, brief, call_tool) returns it.
    # failed holds each call whose last result was an error, and watched(name, args) has counted its attempts.
    for error in failed.values():
        # A transient error, such as an archive that never answered, keeps its own details: attempted_query and attempts.
        if error.get("errorCategory") == "transient":
            details = {k: v for k, v in error.items() if k not in ("errorCategory", "description", "isRetryable")}
            # failure(category, description, retryable, ...) adds the results that did work, and who.if_it_fails: what is still possible.
            return failure("transient", error["description"], retryable=error["isRetryable"], subagent=who.name, **details,
                           partial_results=worked, recovery_suggestion=who.if_it_fails), run.calls

    # A run cut off, or one that ends without a word, has no answer.
    # Passed on as a finding, an empty message would read "nothing found".
    if not run.finished or not run.answer.strip():
        how = "ended without an answer" if run.finished else f"stopped early: {run.stopped_by}"
        return failure("unfinished", f"{who.name} {how}", retryable=True, subagent=who.name,
                       partial_results=worked, recovery_suggestion=who.if_it_fails), run.calls
    return ok({"subagent": who.name, "findings": run.answer}), run.calls
