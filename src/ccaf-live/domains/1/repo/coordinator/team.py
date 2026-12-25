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

# Names for the types below, from the inside out.
# The tools a subagent asked for, in order: ["read_policy"].
ToolsUsed = list[str]

# What one run gives back: the tool result for the coordinator, then those tools.
RunResult = tuple[dict, ToolsUsed]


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
# TEAM is a dict made by a short for loop in braces: each subagent under its own name.
#   {who.name: who for ...}  makes the dict: a name -> its subagent
#   for who in [...]         goes through the three subagents in the list
#   Subagent("...", ...)     makes one: its name, description, prompt,
#                            tools, and what is possible if it fails
#   "..." "..."              two texts in a row make one long text
#   + RULES                  adds the same two sentences to each prompt
#   ("search_incidents",)    a tuple with one tool name: the comma makes
#                            it a tuple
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


# run_subagent(): runs one subagent on its brief, in a loop of its own.
#   def run_subagent(...)  makes a function with this name
#   client                 the connection to the model
#   who: Subagent          input: the subagent to run, from TEAM
#   brief: str             input: the one message it starts with
#   call_tool              input: the function that runs a tool for it
#   toolbox: dict = ...    the tool definitions by name; SUBAGENT_TOOLS
#                          when the caller gives none
#   -> RunResult           returns two values: the tool result for the
#                          coordinator, and the tools it used
def run_subagent(client, who: Subagent, brief: str, call_tool, toolbox: dict = SUBAGENT_TOOLS) -> RunResult:
    # We start an empty list for the results of the calls that worked.
    worked: list[dict] = []

    # We start an empty dict from each call to its last error, kept until the same call works.
    failed: dict[str, dict] = {}

    # watched(): runs one tool and notes whether it worked, so code can report the failures.
    #   def watched(...)  makes a function inside run_subagent(), so it
    #                     can use worked and failed
    #   name: str         input: the tool's name, "search_incidents"
    #   args: dict        input: the tool's input, {"damage": "storm", ...}
    #   -> dict           returns the tool's result, unchanged
    def watched(name: str, args: dict) -> dict:
        # We run the tool with call_tool(name, args).
        result = call_tool(name, args)

        # We read the JSON object inside the result's content with read_result().
        data = read_result(result["content"])

        # We make one text that names this exact call: the tool's name, then its input as JSON text.
        #   sort_keys=True  the same input gives the same text, so a
        #                   retry of the call finds its earlier error
        call = name + json.dumps(args, sort_keys=True)

        # If the tool failed, we keep its error under the call, with attempts counted up by one.
        if result["isError"]:
            # We take the error of an earlier try of the same call with failed.get(); an empty dict the first time.
            earlier = failed.get(call, {})

            # We count the tries: the earlier number (0 when there is none), plus one.
            attempts = earlier.get("attempts", 0) + 1

            # We store the error under the call's text, with the number of tries in it.
            #   data | {...}  a new dict: the error, with the tries in it
            failed[call] = data | {"attempts": attempts}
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

    # We run the subagent's own loop with run_agent(): it starts from the brief and nothing else.
    #   brief                its only message: no history comes with it
    #   system=who.prompt    its own instructions, not the coordinator's
    #   tools=[... for ...]  only the tools that who.tools names
    #   toolbox[t]           finds a tool's definition by its name
    #   call_tool=watched    watched() will run its tools (no () behind
    #                        it: we pass it on, not call it)
    run = run_agent(client, brief, system=who.prompt, tools=[toolbox[t] for t in who.tools], call_tool=watched)

    #   Good practice: build each subagent failure in code from the tool's own error, in one fixed shape (kind, query, tries, partial results), so the coordinator can decide.

    #   Bad practice: letting each subagent report failures in its own words: a search that never ran can come back as "no incidents found", which reads like a clean result.

    # Step 6:

    # We go through the errors that were never followed by a working call.
    for error in failed.values():
        # If an error is transient, such as an archive that never answered, we return it in one fixed shape.
        if error.get("errorCategory") == "transient":
            # We start an empty dict for the error's own details, such as attempted_query and attempts.
            details = {}

            # We go through the error's keys, each with its value.
            #   for key, value in ...  takes each pair apart into two names
            for key, value in error.items():
                # If the key is not one of the three that failure() writes itself, we keep it in details.
                if key not in ("errorCategory", "description", "isRetryable"):
                    details[key] = value

            # We return the error in one fixed shape, built by failure(), together with the tools used.
            #   failure(...)             builds the error as a tool result
            #   error["description"]     what failed, in the tool's words
            #   retryable=...            whether another try can help
            #   subagent=who.name        who failed: "incident-search"
            #   **details                its keys, each as a named input
            #   partial_results=worked   what the calls that worked found
            #   recovery_suggestion=...  what is still possible without it
            #   return A, B              gives back the error and run.calls
            return failure("transient", error["description"], retryable=error["isRetryable"], subagent=who.name, **details,
                           partial_results=worked, recovery_suggestion=who.if_it_fails), run.calls

    # If the run was cut off or ended without a word, it has no answer (passed on as a finding, an empty message would read "nothing found"), so we report it as unfinished.
    if not run.finished or not run.answer.strip():
        # We say in words how it ended, for the error's description: if the loop ended by itself, it ended without an answer.
        if run.finished:
            how = "ended without an answer"
        else:
            # The loop was cut off, so we say so, with the reason from run.stopped_by, such as "round limit".
            how = f"stopped early: {run.stopped_by}"

        # We return an "unfinished" error in the same fixed shape, together with the tools used.
        #   f"{who.name} {how}"      "synthesis ended without an answer"
        #   retryable=True           another try can help
        #   partial_results=worked   what the calls that worked found
        #   recovery_suggestion=...  what is still possible without it
        #   return A, B              gives back the error and run.calls
        return failure("unfinished", f"{who.name} {how}", retryable=True, subagent=who.name,
                       partial_results=worked, recovery_suggestion=who.if_it_fails), run.calls

    # The run finished with an answer, so we return it as the findings, together with the tools used.
    #   ok({...})               wraps the dict as a tool result
    #   "findings": run.answer  the subagent's last message, nothing more
    #   return A, B             gives back the result and run.calls
    return ok({"subagent": who.name, "findings": run.answer}), run.calls
