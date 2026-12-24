"""
C4.3 · The same agent in the Claude Agent SDK, which runs the loop for you

  python -m agent.sdk_agent          prints what the SDK is given, no key needed
  python -m agent.sdk_agent --live   real Claude explores with the real Grep, Glob and Read
  python -m agent.sdk_agent --live "Where is a booking saved?"

You write no loop here, but the rule stays: read how the run ended before you call its text an answer.
"""

from __future__ import annotations

import sys

from agent.explorer import MAX_ROUNDS, Exploration, in_short
from agent.prompts import SYSTEM
from agent.tools import ROOT
from claude_env import LIVE, MODEL, require_key

BUILT_IN = ["Grep", "Glob", "Read"]  # nothing that writes or runs a command


async def _explore(question: str) -> Exploration:
    from claude_agent_sdk import AssistantMessage, ClaudeAgentOptions, ResultError, ResultMessage, ToolUseBlock, query

    options = ClaudeAgentOptions(
        model=MODEL, system_prompt=SYSTEM, cwd=ROOT, tools=BUILT_IN,
        setting_sources=[],  # none of your own Claude Code settings
        permission_mode="dontAsk",  # reading inside cwd runs; what would need a yes, like a file outside it, is denied
        max_turns=MAX_ROUNDS)  # the safety net
    run = Exploration(stopped_by="no result")
    try:
        async for message in query(prompt=question, options=options):
            if isinstance(message, AssistantMessage):
                for block in (b for b in message.content if isinstance(b, ToolUseBlock)):
                    run.calls.append(in_short(block))
                    print(f"  {run.calls[-1]}")
            elif isinstance(message, ResultMessage):
                # "success" only says that the loop ended. A refusal has it too, so read stop_reason and is_error as well.
                run.answer, run.rounds = message.result or "", message.num_turns
                run.stopped_by = str(message.stop_reason) if message.subtype == "success" else message.subtype
                run.finished = bool(run.answer) and not message.is_error and run.stopped_by == "end_turn"
    except ResultError as problem:  # raised after an error result: a refusal, a failed request, or max_turns
        run.finished = False
        if run.stopped_by != "refusal":
            run.stopped_by = problem.terminal_reason or str(problem)  # "api_error", "max_turns"
    return run


def explore(question: str) -> Exploration:
    """One question to a real Agent SDK agent."""
    import asyncio

    require_key()
    return asyncio.run(_explore(question))


def main() -> None:
    from evals.flow_check import QUESTION

    question = " ".join(word for word in sys.argv[1:] if not word.startswith("--")) or QUESTION
    print(f"question: {question}\ntools: {', '.join(BUILT_IN)}, inside {ROOT.parent.name}/{ROOT.name}/\nmax_turns: {MAX_ROUNDS}")
    if LIVE:
        print(explore(question).report())


if __name__ == "__main__":
    main()
