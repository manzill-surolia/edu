"""
Runs one subagent on one brief, in a conversation of its own.

  - The coordinator uses it for every Agent call (coordinator/).
  - The research and synthesis runs use it too.
"""

from __future__ import annotations

from coordinator.loop import talk, tool_result
from sources import tools
from subagents.team import AGENTS


# run_subagent(): runs one subagent on one brief, in a conversation of its own.
#   def run_subagent(...)    makes a function; run_call() in
#                            coordinator/calls.py runs it
#   client                   the connection to the model
#   name: str                input: the subagent's name, "web-search"
#   brief: str               input: its brief, the one first message
#   run_tool=tools.run_tool  the function that runs one tool; it can be
#                            replaced, as errors/deadline.py does
#   **extra                  more inputs by name, for the API
#   -> str                   returns the subagent's final text, its report
def run_subagent(client, name: str, brief: str, run_tool=tools.run_tool, **extra) -> str:
    # AGENTS[name] gives the subagent's definition: its prompt and the names of its tools.
    agent = AGENTS[name]

    # run_calls(): runs the tool calls of one reply.
    #   def run_calls(...)  a function inside run_subagent(); talk() runs it
    #   calls: list         input: the reply's tool calls (tool_use blocks)
    #   -> list[dict]       returns one tool_result for each call, in order
    def run_calls(calls: list) -> list[dict]:
        # results starts empty and gets one tool_result per call.
        results = []

        # We go through the tool calls one by one.
        for call in calls:
            # We try to run the tool; a wrong file name raises LookupError, and the except part below takes it.
            try:
                # run_tool(call.name, call.input) runs the tool and gives its output: run_tool("search_web", {"query": ...}).
                output = run_tool(call.name, call.input)

                # tool_result() wraps the output for the call's id, and we add it to results.
                results.append(tool_result(call, output))

            # A wrong file name raises LookupError: the error goes back to the subagent, so it can read it and correct itself.
            except LookupError as exc:
                # str(exc) gives the error's text: "No document 'x.pdf'. Available: ...".
                error_text = str(exc)

                # tool_result() wraps that text with failed=True (an is_error result), and we add it to results.
                results.append(tool_result(call, error_text, failed=True))

        # We return the results, all sent back in one message.
        return results

    #   Good practice: start each subagent with a complete brief, its own system prompt and only its tools, because it sees none of the coordinator's conversation.

    #   Bad practice: a brief that assumes the subagent knows the question or the other agents' results: it starts with nothing else, so it guesses or searches the wrong thing.

    # Step 3:

    # talk() starts a new conversation: the agent's own prompt, only its tools (looked up in tools.TOOLS), and the brief as the one first message; extra goes to the API.
    #   agent["prompt"]                the subagent's own system prompt
    #   [tools.TOOLS[t] for t in ...]  the definitions of its tools only
    #   brief                          the one first message
    #   run_calls                      runs the tools it asks for
    #   **extra                        lays extra out, name by name
    return talk(client, agent["prompt"], [tools.TOOLS[t] for t in agent["tools"]], brief, run_calls, **extra)
