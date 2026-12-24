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


# We define run_subagent(): it runs one subagent on its brief and returns (-> tuple) the tool result for the coordinator and the tools it used; `toolbox` holds the tool definitions that who.tools names.
def run_subagent(client, who: Subagent, brief: str, call_tool, toolbox: dict = SUBAGENT_TOOLS) -> tuple[dict, list[str]]:
    # We start an empty list for the results of the calls that worked.
    worked: list[dict] = []

    # We start an empty dict from each call to its last error, kept until the same call works.
    failed: dict[str, dict] = {}

    # We define watched(): it runs one tool with call_tool() and notes whether it worked, so the subagent's failures can be reported in code.
    def watched(name: str, args: dict) -> dict:
        # We run the tool with call_tool(name, args).
        result = call_tool(name, args)

        # We read the JSON inside the result with read_result(), and name the call by its tool name plus its input as JSON text (sort_keys keeps the same input the same text).
        data, call = read_result(result["content"]), name + json.dumps(args, sort_keys=True)

        # If the tool failed, we keep its error under the call, with attempts counted up by one (`a | b` merges two dicts).
        if result["isError"]:
            failed[call] = data | {"attempts": failed.get(call, {}).get("attempts", 0) + 1}
        else:
            # It worked, so we remove any earlier error of the same call (pop with None doesn't fail when it isn't there).
            failed.pop(call, None)

            # We append what it found to worked.
            worked.append(data)

        # We return the result unchanged, so the subagent's loop sees it as it is.
        return result

    #   Good practice: treat every subagent as a fresh conversation: it knows only its brief and its system prompt, and only its last message comes back to you.

    #   Bad practice: assuming a subagent saw the coordinator's conversation and writing "check the claim we discussed": it can't know which one, so it guesses.

    # Step 4:

    # We run the subagent's own loop with run_agent(): the brief as its only message, its own prompt as system, only the tools who.tools names, and watched() to run them.
    run = run_agent(client, brief, system=who.prompt, tools=[toolbox[t] for t in who.tools], call_tool=watched)

    #   Good practice: build each subagent failure in code from the tool's own error, in one fixed shape (kind, query, tries, partial results), so the coordinator can decide.

    #   Bad practice: letting each subagent report failures in its own words: a search that never ran can come back as "no incidents found", which reads like a clean result.

    # Step 6:

    # We go through the errors that were never followed by a working call.
    for error in failed.values():
        # If an error is transient, such as an archive that never answered, we return it in one fixed shape.
        if error.get("errorCategory") == "transient":
            # We keep the error's own details, such as attempted_query and attempts, leaving out the three keys failure() writes itself (the braces are a short for loop).
            details = {k: v for k, v in error.items() if k not in ("errorCategory", "description", "isRetryable")}

            # We return failure(category, description, retryable, ...) with those details (`**` passes a dict as named arguments), the results that did work and who.if_it_fails, plus run.calls.
            return failure("transient", error["description"], retryable=error["isRetryable"], subagent=who.name, **details,
                           partial_results=worked, recovery_suggestion=who.if_it_fails), run.calls

    # If the run was cut off or ended without a word, it has no answer (passed on as a finding, an empty message would read "nothing found"), so we report it as unfinished.
    if not run.finished or not run.answer.strip():
        # We say how it ended with `if ... else`: without an answer, or stopped early with its run.stopped_by.
        how = "ended without an answer" if run.finished else f"stopped early: {run.stopped_by}"

        # We return failure("unfinished", ...) with the results that did work and who.if_it_fails, plus run.calls.
        return failure("unfinished", f"{who.name} {how}", retryable=True, subagent=who.name,
                       partial_results=worked, recovery_suggestion=who.if_it_fails), run.calls

    # The run finished with an answer, so we return ok() with the subagent's name and its findings, plus run.calls.
    return ok({"subagent": who.name, "findings": run.answer}), run.calls
