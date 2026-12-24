"""
Runs one subagent on one brief, in a conversation of its own.

  - The coordinator uses it for every Agent call (coordinator/).
  - The research and synthesis runs use it too.
"""

from __future__ import annotations

from coordinator.loop import talk, tool_result
from sources import tools
from subagents.team import AGENTS


# We define run_subagent(): it runs one subagent on one brief in a conversation of its own and returns its final text (-> str); `run_tool` can be replaced, as errors/deadline.py does to add a deadline.
def run_subagent(client, name: str, brief: str, run_tool=tools.run_tool, **extra) -> str:
    # AGENTS[name] gives the subagent's definition: its prompt and the names of its tools.
    agent = AGENTS[name]

    # We define run_calls(): talk() calls it with the tool calls of one reply, and it returns one tool_result for each.
    def run_calls(calls: list) -> list[dict]:
        # results starts empty and gets one tool_result per call.
        results = []

        # We go through the tool calls one by one.
        for call in calls:
            # run_tool(call.name, call.input) runs the tool, and tool_result() wraps its output for the call's id.
            try:
                results.append(tool_result(call, run_tool(call.name, call.input)))

            # A wrong file name raises LookupError: the error text goes back with failed=True, so the subagent can read it and correct itself.
            except LookupError as exc:
                results.append(tool_result(call, str(exc), failed=True))

        # We return the results, all sent back in one message.
        return results

    #   Good practice: start each subagent with a complete brief, its own system prompt and only its tools, because it sees none of the coordinator's conversation.

    #   Bad practice: a brief that assumes the subagent knows the question or the other agents' results: it starts with nothing else, so it guesses or searches the wrong thing.

    # Step 3:

    # talk() starts a new conversation: the agent's own prompt, only its tools (looked up in tools.TOOLS), and the brief as the one first message; extra goes to the API.
    return talk(client, agent["prompt"], [tools.TOOLS[t] for t in agent["tools"]], brief, run_calls, **extra)
