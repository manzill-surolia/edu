"""
The agent loop: stop_reason decides what the support agent does next.

Claude asks for tools; this loop runs them and sends the results back.
  - It stops when Claude ends its turn; any other stop is reported.
  - The hooks around each tool take the Agent SDK's PreToolUse and
    PostToolUse dicts, so one hook works in both.

Run:
  python -m agent.loop          scripted replies, no key needed
  python -m agent.loop --live   real Claude (key in .env)
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from claude_env import MODEL

MAX_ROUNDS = 12  # safety net only
PREFIX = "mcp__support__"  # the Agent SDK and Claude Code name an MCP tool mcp__<server>__<tool>


@dataclass
class Run:
    """What happened in one conversation."""
    answer: str = ""
    finished: bool = False  # True only when Claude ended its turn normally
    calls: list[str] = field(default_factory=list)  # tools that Claude asked for, in order


def quiet(line: str) -> None:
    """The default log: say nothing."""


def short_name(tool_name: str) -> str:
    return tool_name.removeprefix(PREFIX)


def use_tool(block, call_tool, before_tool, after_tool) -> dict:
    """One tool call: hook before, the tool itself, hook after.

    The hooks take and return the Agent SDK's PreToolUse and PostToolUse
    dicts, so a hook written for this loop also works in the SDK.
    """
    event = {"tool_name": PREFIX + block.name, "tool_input": block.input, "tool_use_id": block.id}
    if before_tool:
        choice = before_tool({"hook_event_name": "PreToolUse", **event}).get("hookSpecificOutput", {})
        if choice.get("permissionDecision") == "deny":  # the tool never runs; Claude gets the reason
            return {"content": [{"type": "text", "text": choice.get("permissionDecisionReason", "Blocked.")}], "isError": True}
    result = call_tool(block.name, block.input)
    if after_tool and not result["isError"]:
        change = after_tool({"hook_event_name": "PostToolUse", "tool_response": result["content"], **event})
        new = change.get("hookSpecificOutput", {}).get("updatedToolOutput")
        if new is not None:
            result = {"content": new, "isError": False}
    return result


#   Good practice: send the whole conversation, as a list of messages, on every API call, because the model keeps no memory between calls: the list is all it knows.

#   Bad practice: sending only the newest message each time: the model forgets what the customer said earlier and the tool results it already got.

# We define run_agent(): it loops while the model asks for tools, at most MAX_ROUNDS times, and returns a Run (-> Run); call_tool(name, input) returns {"content": [...], "isError": bool}.
def run_agent(client, request: str, *, system: str, tools: list[dict], call_tool,
              before_tool=None, after_tool=None, log=quiet) -> Run:
    # Step 1:

    # The conversation starts as a list with one user message, the customer's request; every round sends the whole list.
    messages = [{"role": "user", "content": request}]

    # log(line) prints the [1] line, so the run shows what the customer asked.
    log(f"[1] customer: {request}")

    # We start an empty Run() for the result, and count the resends from 0.
    run, resends = Run(), 0

    # We go round at most MAX_ROUNDS times, a safety net only (range(1, MAX_ROUNDS + 1) counts round_no from 1).
    for round_no in range(1, MAX_ROUNDS + 1):
        # We send the system prompt, the tools and the whole list of messages to the model with client.messages.create().
        response = client.messages.create(model=MODEL, max_tokens=16000, system=system, tools=tools, messages=messages)

        # If the reply broke a strict schema (stop_reason "schema_enforcement_failed") and nothing was resent yet, we throw it away and run nothing.
        if response.stop_reason == "schema_enforcement_failed" and resends == 0:
            # We count the resend, so this happens only once.
            resends += 1

            # continue starts the next round, which asks once more with the same messages.
            continue

        #   Good practice: decide what to do next from stop_reason (the API's label for why the model stopped), not from the reply's text, and keep each whole reply in the history.

        #   Bad practice: ending the loop because the reply has text in it: "checking both orders" comes with tool requests, and the agent stops before they run.

        # Step 2:

        # We keep the whole reply, tool requests included, in the history as an assistant message.
        messages.append({"role": "assistant", "content": response.content})

        # log(line) prints [2] with response.stop_reason: "tool_use" while the model waits for tool results, "end_turn" when it has finished.
        log(f"[2] round {round_no}: stop_reason = {response.stop_reason}")

        # If stop_reason is "tool_use", the model asks for tools, so we run them.
        if response.stop_reason == "tool_use":
            # results collects this reply's tool results; it starts empty.
            results = []

            #   Good practice: run every tool_use block in the model's reply and return each result with its tool_use_id; the model only asks for tools, and your code runs them.

            #   Bad practice: running only the first tool call of a reply: the other calls get no tool_result, and the API refuses the next request.

            # Step 3:

            # We go through every tool_use block in the reply and skip the text blocks (the brackets are a short for loop).
            for block in (b for b in response.content if b.type == "tool_use"):
                # use_tool(block, call_tool, before_tool, after_tool) runs the hook before, then the tool, then the hook after.
                result = use_tool(block, call_tool, before_tool, after_tool)

                # Each tool_result carries the tool_use_id of its request; a failure goes back too, marked is_error.
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": result["content"], "is_error": result["isError"]})

                # run.calls keeps the names of the tools the model asked for, in order.
                run.calls.append(block.name)

                # We log the [3] line: the tool, its input as JSON (json.dumps), and "ok" or "error".
                log(f"[3]   {block.name}({json.dumps(block.input)}) -> {'error' if result['isError'] else 'ok'}")

            #   Good practice: send all the tool results of one reply together in the very next user message, then call the model again, so it decides with every answer in front of it.

            #   Bad practice: calling the model again before the tool results are in the history: the API refuses the request, and the model never sees the details it asked for.

            # Step 4:

            # All the results go back together, as the next user message.
            messages.append({"role": "user", "content": results})

            # We log the [4] line: how many results went back.
            log(f"[4]   {len(results)} result(s) sent back")

            # continue starts the next round: the model reads the results and decides what to do next.
            continue

        #   Good practice: treat only stop_reason "end_turn" as a finished answer; report max_tokens (the reply ran out of room), a refusal or a round limit as unfinished.

        #   Bad practice: showing whatever text came back as the answer: a reply cut off by max_tokens reaches the customer as half a sentence.

        # Step 5:

        # run.finished is True only when stop_reason is "end_turn", the model's normal end of its turn.
        run.finished = response.stop_reason == "end_turn"

        # On "end_turn" the answer is the reply's text blocks joined; on any other reason it names the stop_reason instead.
        run.answer = ("".join(b.text for b in response.content if b.type == "text") if run.finished
                      else f"[stopped early: {response.stop_reason}]")

        # We log the [5] line with the answer.
        log(f"[5] answer: {run.answer}")

        # We return the Run: the answer, whether it finished, and the tools called.
        return run

    # If all MAX_ROUNDS rounds passed with no end, the answer says the round limit was reached.
    run.answer = "[stopped: round limit reached]"

    # We log that there is no answer, and why.
    log(f"no answer: {run.answer}")

    # We return the unfinished Run (run.finished stays False).
    return run


def main() -> None:
    from agent.prompts import SYSTEM
    from claude_env import get_client
    from demo import loop_replies
    from explain import explained
    from mcp_server.server import TOOLS, call_tool

    say = explained({
        1: "The customer's message opens the conversation. The API keeps nothing, so the code sends all of it again each round.",
        2: "Look at stop_reason, not at the text. tool_use means Claude is waiting for results, so the loop goes on.",
        3: "Claude only asks. Your code runs the tool, and there can be several in one reply.",
        4: "All results go back in one message. Then Claude decides what to do next.",
        5: "end_turn means Claude is finished, so the loop stops. Any other reason is reported as unfinished.",
    })
    run_agent(get_client(loop_replies.SCRIPT), loop_replies.REQUEST, system=SYSTEM, tools=TOOLS, call_tool=call_tool, log=say)


if __name__ == "__main__":
    main()
