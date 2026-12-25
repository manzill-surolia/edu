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
# (285 on the Opus 5.6 model, says the tool use page). Used for the guess.
TOOL_PROMPT = 285


def count_tokens(client, **request) -> tuple[int, bool]:
    """Input tokens of a request, and whether the API counted them."""
    counter = getattr(client.messages, "count_tokens", None)
    if counter is None:  # the scripted client: about 4 characters a token
        guess = len(json.dumps(request, default=str)) // 4
        return guess + (TOOL_PROMPT if request.get("tools") else 0), False
    return counter(model=MODEL, **request).input_tokens, True


#   Good practice: give each job only the tools it needs, because every tool definition is sent with every request and takes context, used or not.

#   Bad practice: giving every job the full list of tools: the unused definitions take room in every request, and the model has more wrong tools to choose from.

# fit_tools(): measures what the tool definitions take of a request, logs it, and returns only the job's tools.
#   def fit_tools(...)    makes a function with this name
#   client                input: the connection to the model
#   job: str              input: the job's name, "support"
#   system: str           input: the instructions of the request
#   messages: list[dict]  input: the conversation of the request
#   log=quiet             input: where log lines go; quiet drops them
#   -> list[dict]         returns the job's tools, each one a dict
def fit_tools(client, job: str, system: str, messages: list[dict], log=quiet) -> list[dict]:
    # Step 8:

    # count_tokens() counts the request with no tools; its two results fill two names.
    #   bare               the input tokens of the request without any tool
    #   counted            True if the API counted them, False for a guess
    #   system=system      the instructions, passed by name
    #   messages=messages  the conversation, passed by name
    bare, counted = count_tokens(client, system=system, messages=messages)

    # If the API counted the tokens, the word for the log is "counted".
    if counted:
        how = "counted"
    else:
        # If not, the tokens are only a guess, so the word for the log is "guessed".
        how = "guessed"

    # The same request with every tool, then with the job's tools; what it has more than bare is what the tools take.
    #   ("every tool", EVERY_TOOL)  the first pair: a name and all 18 tools
    #   (job, JOBS[job])            the second pair: the job and its tools
    #   for name, tools in ...      takes each pair apart into two names
    for name, tools in (("every tool", EVERY_TOOL), (job, JOBS[job])):
        # count_tokens(..., tools=tools) counts the same request with these tools.
        #   whole, _ = ...  two results fill two names
        #   whole           the input tokens with the tools
        #   _               a name for the second result, which nobody reads
        whole, _ = count_tokens(client, system=system, messages=messages, tools=tools)

        # We log how many tools there are, and how many of the tokens they take.
        #   len(tools)    how many tools were sent: 18, then 5
        #   whole - bare  the tokens that the tools add
        #   :,            writes 2229 as 2,229
        #   ({how})       "counted" or "guessed", in brackets
        log(f"[8] {name}, {len(tools)}: {whole - bare:,} of {whole:,} tokens are tools ({how})")

    # Only the job's tools go back. LongCase picks them once: tools open every request, so with prompt caching on (it is off here) a new list would void the cache.
    return JOBS[job]
