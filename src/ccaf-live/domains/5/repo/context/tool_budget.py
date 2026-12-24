"""
Which tools a request gets, and what their definitions take of it.

Each tool's name, description and schema go with every request.
  - The bank's assistant has 18 tools; one job needs a few of them.
  - The tokens are counted by the API's token counting endpoint,
    and guessed when there is no key.
"""

from __future__ import annotations

import json

from agent.loop import quiet
from claude_env import MODEL
from tools import bank_tools, code_tools, desk_tools, market_tools

# The tools each job of the bank's assistant needs, and nothing more.
JOBS = {
    "support": bank_tools.TOOLS,
    "identify": desk_tools.TOOLS,
    "research": list(market_tools.TOOLS.values()),
    "explore": [*code_tools.LOOK, code_tools.SAVE],
}
EVERY_TOOL = [tool for tools in JOBS.values() for tool in tools]

# Tokens the API adds as its own tool-use prompt when tools are sent
# (285 on Claude Opus 5.6, says the tool use page). Used for the guess.
TOOL_PROMPT = 285


def count_tokens(client, **request) -> tuple[int, bool]:
    """Input tokens of a request, and whether the API counted them."""
    counter = getattr(client.messages, "count_tokens", None)
    if counter is None:  # the scripted client: about 4 characters a token
        guess = len(json.dumps(request, default=str)) // 4
        return guess + (TOOL_PROMPT if request.get("tools") else 0), False
    return counter(model=MODEL, **request).input_tokens, True


def fit_tools(client, job: str, system: str, messages: list[dict], log=quiet) -> list[dict]:
    """Measure what the tools take of a request; return the job's tools."""
    # Step 8: Measure the context that tool definitions consume, and send only the job's tools.
    #
    #   Every tool's name, description and schema go with each request, used or not, and the API adds its own tool-use prompt when there are tools. The bank's assistant has 18 tools and the support desk needs 5 of them, so the other 13 would take room in every request of Elena Marsh's long talk.
    #
    #   Good practice: give each job only the tools it needs, because every tool definition is sent with every request and takes context, used or not.
    #   Bad practice: giving every job the full list of tools: the unused definitions take room in every request, and Claude has more wrong tools to choose from.
    #
    #   So code counts the same request without tools, with every tool and with the job's tools, and gives the talk only the job's: fit_tools(client, job, system, messages, log) returns JOBS[job].
    # count_tokens(client, system=system, messages=messages) counts the request with no tools: by the API's counting endpoint, or a guess offline.
    bare, counted = count_tokens(client, system=system, messages=messages)
    how = "counted" if counted else "guessed"
    # The same request with every tool, then with the job's tools; what it has more than bare is what the tools take.
    for name, tools in (("every tool", EVERY_TOOL), (job, JOBS[job])):
        whole, _ = count_tokens(client, system=system, messages=messages, tools=tools)
        log(f"[8] {name}, {len(tools)}: {whole - bare:,} of {whole:,} tokens are tools ({how})")
    # Only the job's tools go back. LongCase picks them once: tools open every request, so with prompt caching on (it is off here) a new list would void the cache.
    return JOBS[job]
