"""
Runs a coordinator that delegates research to subagents.

  - The coordinator has only the Agent tool, and writes each brief.
  - Each brief must stand alone: it is the subagent's only message.
  - This file writes out what the Agent SDK does for you;
    the same team on the SDK is in coordinator/agent_sdk.py.

Run:
  python -m coordinator.delegate         scripted replies, no key needed
  python -m coordinator.delegate --live  real Claude in every role
"""

from __future__ import annotations

from coordinator.calls import run_call
from coordinator.loop import AgentStopped, quiet, talk, tool_result, wrap
from findings.attribution import percentages
from sources.library import BY_SOURCE
from sources.tools import TOOLS
from subagents.team import AGENTS, RESEARCHERS

# AgentCall: one Agent call as the record keeps it: agent, brief, report, ran, known.
AgentCall = dict

# AgentCalls: every Agent call of one run, in the order they came.
AgentCalls = list[AgentCall]

#   Good practice: give the coordinator only the Agent tool, so the only way it can answer is through its subagents.

#   Bad practice: in the Agent SDK, listing tools in allowed_tools and thinking that limits them: it only skips the permission prompt; the tools option decides what the model has.

# Step 1:

# ALLOWED_TOOLS lists the names of the tools the coordinator gets: only "Agent", the tool that starts a subagent.
ALLOWED_TOOLS = ["Agent"]

# ROLE states the goal and what a good answer needs, not fixed steps, so the model can choose which subagents a question needs; the other programs with a coordinator start from the same ROLE.
ROLE = ("You coordinate a research team. Goal: an answer that covers every part of the question and gives a source and "
        "date for each claim. Split the question into parts that don't overlap, choose only the subagents it needs, and "
        "put into each brief everything that subagent has to know.")

# PROMPT is ROLE with more instructions added at the end (+): findings from more than one subagent go to synthesis, an open part is delegated again, then the answer comes.
PROMPT = ROLE + (" Findings from more than one subagent go to synthesis. If a part of the question is still open after "
                 "that, delegate again with a narrower brief. Then reply with the answer.")

# AGENT_TOOL defines the Agent tool: its description lists every subagent in AGENTS with "\n".join, and strict input_schema allows only subagent_type, description and prompt.
AGENT_TOOL = {
    "name": "Agent", "strict": True,
    "description": "Start a subagent. It cannot see this conversation or other subagents' reports: everything it "
                   "needs must be in prompt. Only its final report comes back.\n"
                   + "\n".join(f"- {name}: {agent['description']}" for name, agent in AGENTS.items()),
    "input_schema": {
        "type": "object", "additionalProperties": False, "required": ["subagent_type", "description", "prompt"],
        "properties": {
            "subagent_type": {"type": "string", "enum": list(AGENTS)},
            "description": {"type": "string", "description": "The task in three to five words"},
            "prompt": {"type": "string", "description": "The full brief, including any findings to work from"}}},
}

# ALL_TOOLS maps every tool name to its definition: Agent and the research tools of TOOLS (`**TOOLS` lays that dict out inside this one).
ALL_TOOLS = {"Agent": AGENT_TOOL, **TOOLS}


def coordinate(client, question: str, run_calls, prompt: str = PROMPT, **extra) -> str:
    """The coordinator's own conversation. Every page that has a coordinator starts it here."""
    return talk(client, prompt, [ALL_TOOLS[name] for name in ALLOWED_TOOLS], question, run_calls, **extra)


def missing_from(brief: str, reports: list[str]) -> list[str]:
    """What the research reports say and the brief leaves out: their sources, and their percentages. A finding without
    a number still needs a reader."""
    said = " ".join(reports)
    return [s for s in BY_SOURCE if s in said and s not in brief] + sorted(percentages(said) - percentages(brief))


# run_team(): lets the coordinator work with the whole team, and keeps a record of every Agent call.
#   def run_team(...)          makes a function; main() runs it
#   client                     the connection to the model
#   question: str              input: "Does working from home change how
#                              often staff resign, ...?"
#   log=quiet                  where the log goes; quiet writes it nowhere
#   -> tuple[str, AgentCalls]  returns the answer and the record of calls
def run_team(client, question: str, log=quiet) -> tuple[str, AgentCalls]:
    # record starts as an empty list; every Agent call, run or refused, is added to it as a dict.
    record: AgentCalls = []

    # run_calls(): runs the Agent calls of one reply, or refuses a synthesis brief that leaves findings out.
    #   def run_calls(...)  a function inside run_team(); talk() runs it
    #   calls: list         input: the reply's Agent calls (tool_use blocks)
    #   -> list[dict]       returns one tool_result for each call, in order
    def run_calls(calls: list) -> list[dict]:
        # results starts empty and gets one tool_result per call, in the order of the calls.
        results = []

        # We go through the calls one by one; each is a tool_use block whose input holds subagent_type, description and prompt.
        for call in calls:
            #   Good practice: let the model pick the subagent and write each brief, and describe every subagent clearly in the Agent tool, because the model chooses from those descriptions.

            #   Bad practice: fixing in code which subagent runs, or vague descriptions such as "helper": the coordinator can't fit the team to the question, or sends work to the wrong one.

            # Step 2:

            # We read the subagent the model chose (its subagent_type, "web-search") into name.
            name = call.input["subagent_type"]

            # We read the brief the model wrote for it (its prompt) into brief.
            brief = call.input["prompt"]

            # The log line shows who got which task, in the three-to-five-word description that the model wrote for it.
            log(f"[2] coordinator -> {name}: {call.input['description']}")

            #   Good practice: put every finding a subagent needs, with its source and date, in its prompt, because a subagent sees only the prompt it is given.

            #   Bad practice: a brief such as "Combine the findings above" (the scripted first try): "above" is a conversation synthesis never sees, so it has no source or number.

            # Step 4:

            # reports starts empty and gets the reports of the research subagents that really ran so far.
            reports = []

            # We go through the record, one earlier Agent call (entry) at a time, in their order.
            for entry in record:
                # If the call went to a research subagent (in RESEARCHERS) and really ran, we add its report to reports.
                if entry["agent"] in RESEARCHERS and entry["ran"]:
                    reports.append(entry["report"])

            # If the brief is for synthesis, missing_from(brief, reports) lists the source names and percentages that the reports have and the brief leaves out.
            if name == "synthesis":
                lost = missing_from(brief, reports)
            else:
                # Only a synthesis brief is checked, so any other brief loses nothing: lost is [].
                lost = []

            # A synthesis brief that loses one of them, or that comes before any research (not reports), is not run; in the Agent SDK a PreToolUse hook on the Agent tool could make the same check.
            if name == "synthesis" and (lost or not reports):
                # We log the refusal with the first 60 characters of the brief (brief[:60]).
                log(f"[4]   refused, the brief was: \"{brief[:60]}\"")

                # We log how many sources and percentages the brief left out, len(lost).
                log(f"      sources and percentages left out: {len(lost)}")

                # The refused call goes into the record with ran set to False, so the checks at the end can tell it apart.
                record.append({"agent": name, "brief": brief, "report": "", "ran": False})

                # The reason names what is missing: the items of lost joined by ", ", or 'all research' when lost is empty.
                #   "..." f"..."           two texts in a row make one text
                #   ', '.join(lost)        "mentoring-review.pdf, 28%"
                #   ... or 'all research'  this text if lost is empty
                reason = ("Not run. The subagent sees only your prompt. Put every finding in it, with source and date. "
                          f"Missing: {', '.join(lost) or 'all research'}")

                # tool_result(call, reason, failed=True) sends the coordinator an error (is_error) with that reason, so it can write the brief again.
                results.append(tool_result(call, reason, failed=True))

                # continue skips the rest of the loop, so this subagent never runs, and we go on to the next call.
                continue

            # run_call(client, call) runs the subagent on its brief and returns its tool_result, or errors/context.py's structure if it failed.
            result = run_call(client, call)

            # The subagent's report is the text in the result's "content".
            report = result["content"]

            # We log that the subagent started with one message, the brief, and how long it was, len(brief).
            log(f"[3]   fresh context: 1 message, {len(brief)} characters")

            # We log how long the report that came back is, len(report).
            log(f"      report back: {len(report)} characters")

            # We add the call to record, so the checks at the end can see what each subagent was given and gave back.
            #   "ran": not ...    True unless the result is an error
            #   "known": reports  the reports there were when it ran
            record.append({"agent": name, "brief": brief, "report": report, "ran": not result["is_error"],
                           "known": reports})

            # The subagent's tool_result goes into results, for the coordinator's next message.
            results.append(result)

        # We return one result for every call, all sent back to the coordinator in one message.
        return results

    # coordinate() runs the coordinator's conversation with run_calls for its Agent calls; we return its answer and the record.
    #   coordinate(...)  the coordinator's final answer, as text
    #   ..., record      a pair (a tuple): the answer, then the record
    return coordinate(client, question, run_calls), record


# main(): runs the delegation page, prints each step, then the PASS and FAIL checks.
#   def main()  makes a function with this name; the Run line runs it
#   -> None     returns nothing: it prints
def main() -> None:
    # We import get_client(): it gives the scripted client, or the real one with --live.
    from claude_env import get_client

    # We import delegate_replies: it holds this page's scripted replies (SCRIPT) and its QUESTION.
    from demo import delegate_replies

    # We import check(): it prints one PASS or FAIL line.
    from demo.checks import check

    # We import explained(): it makes a print() that puts a step's note above that step's first line.
    from explain import explained

    # say prints like print(), and above the first line that starts with [n] it prints note n of this dict.
    say = explained({
        1: "Agent is the tool that starts subagents. With a search tool as well, the coordinator could skip its team.",
        2: "Claude picks the subagent and writes its brief, the text that says what to do. Code runs it, or sends it back.",
        3: "The brief is the subagent's only message. The coordinator's conversation stays behind; only a final report returns.",
        4: "Synthesis can't know what its brief leaves out. So code refuses to run it and tells the coordinator what is missing.",
        5: "The answer rests on the synthesis brief. So the checks below look in that brief for every source and percentage.",
    })

    # We print the coordinator's allowed tools, joined by ", ".
    say(f"[1] coordinator's allowed tools: {', '.join(ALLOWED_TOOLS)}")

    # For each subagent in AGENTS, we print its name and its tools, or 'no tools' when its list is empty.
    #   AGENTS.items()             each name with its definition
    #   for name, agent in ...     fills two names from each pair
    #   ', '.join(agent['tools'])  its tools as one text: "search_web"
    #   ... or 'no tools'          the second text when the first is ""
    for name, agent in AGENTS.items():
        print(f"      {name}: {', '.join(agent['tools']) or 'no tools'}")

    # run_team() runs the whole team on the QUESTION with the client from get_client(), and gives back the answer and the record of Agent calls.
    #   get_client(...)       the scripted client, or the real one
    #   answer, record = ...  fills two names from the pair
    answer, record = run_team(get_client(delegate_replies.SCRIPT), delegate_replies.QUESTION, log=say)

    #   Good practice: when you test a team of agents, check what each subagent was given, not only the final answer; a fluent answer can hide a finding lost on the way.

    #   Bad practice: judging the run by the final answer alone: it reads just as well when a source was dropped between subagents, so the loss goes unseen.

    # Step 5:

    # ran starts empty and gets the calls that really ran, leaving out the refused ones.
    ran = []

    # We go through the record, one Agent call (entry) at a time, in their order.
    for entry in record:
        # If the call really ran (its "ran" is True), we add it to ran.
        if entry["ran"]:
            ran.append(entry)

    # reports starts empty and gets what the research subagents found.
    reports = []

    # We go through the calls that ran, in their order.
    for entry in ran:
        # If the call went to a research subagent (in RESEARCHERS), we add its report to reports.
        if entry["agent"] in RESEARCHERS:
            reports.append(entry["report"])

    # briefs starts empty and gets what synthesis was given, the last one last.
    briefs = []

    # We go through the calls that ran, in their order.
    for entry in ran:
        # If the call went to synthesis, we add its brief to briefs.
        if entry["agent"] == "synthesis":
            briefs.append(entry["brief"])

    # We print the heading of step 5.
    say("[5] answer:")

    # The answer is printed in short lines by wrap(answer, 6), so it fits the terminal on the web page.
    print(wrap(answer, 6))

    # We check that "Agent" is in ALLOWED_TOOLS (the tool was once called Task).
    check("the coordinator's allowed tools include Agent (once called Task)", "Agent" in ALLOWED_TOOLS)

    # We make a set of the names of the agents that ran, each name once (the braces are a short for loop).
    agents_that_ran = {e["agent"] for e in ran}

    # We make a set of the research subagents' names, RESEARCHERS.
    research_agents = set(RESEARCHERS)

    # We keep the research subagents that ran: & gives the names that are in both sets.
    researchers_that_ran = agents_that_ran & research_agents

    # We check that at least two research subagents ran (len() counts them).
    check("it delegated to at least two research subagents", len(researchers_that_ran) >= 2)

    # We check that the last synthesis brief, briefs[-1], exists and leaves out no source or percentage of the reports (missing_from() gives an empty list).
    #   bool(briefs)           True when synthesis ran once or more
    #   ... and ...            True only when both sides are
    #   not missing_from(...)  True when the last brief lost nothing
    check("the synthesis brief contains every source and percentage found",
          bool(briefs) and not missing_from(briefs[-1], reports))

    # no_synthesis_lost starts True only if synthesis ran at least once (bool(briefs)); a synthesis that lost findings sets it to False.
    no_synthesis_lost = bool(briefs)

    # If synthesis ran, we look at every synthesis that ran.
    if no_synthesis_lost:
        # We go through the calls that ran, in their order.
        for entry in ran:
            # A call that did not go to synthesis has nothing to check, so we go on to the next one (continue).
            if entry["agent"] != "synthesis":
                continue

            # The mistake we look for: a synthesis that ran before any findings were known (its known list is empty).
            if not entry["known"]:
                # That synthesis had no findings to work from, so no_synthesis_lost becomes False.
                no_synthesis_lost = False

                # One such synthesis is enough, so we stop looking (break leaves the for loop).
                break

            # If its brief left out a finding known by then, missing_from() gives a list that is not empty.
            if missing_from(entry["brief"], entry["known"]):
                # That synthesis lost a finding, so no_synthesis_lost becomes False.
                no_synthesis_lost = False

                # One such synthesis is enough, so we stop looking (break leaves the for loop).
                break

    # We check that no synthesis ran on a brief without the findings known by then.
    check("no synthesis ran on a brief without the findings known by then", no_synthesis_lost)


if __name__ == "__main__":
    try:
        main()
    except AgentStopped as exc:  # real Claude can refuse, or run out of tokens
        raise SystemExit(f"No answer: {exc}")
