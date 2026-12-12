"""2C.07 · The Built-in Toolset — What Ships with Claude

Problem: Finding the carriers' published holiday cutoffs needs live web pages,
and checking a week of order counts for outliers needs code that runs somewhere.
Building, hosting and looping over your own search, fetch and sandbox tools is
real work, and an uncapped web search can wander to any site and run up cost.

Solution: Use server tools, which run on Anthropic's side: you declare them,
Claude calls them, and the results come back in the same response. The first
request uses web search and web fetch with a cap on uses and a domain
allow-list, and resumes the turn when the server pauses it. The second runs
Python in Anthropic's code-execution sandbox.

Flow:
  Setup:   declare capped web tools -> declare the code sandbox
  Request: call Claude with the tools -> server-side results come back -> resume on pause_turn ↺
  Answer:  print the text -> list the cited pages -> show what was billed

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# The Anthropic SDK, and the Message type the helpers below read.
import anthropic
from anthropic.types import Message

# The model, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()

# SERVER TOOLS vs CLIENT TOOLS
# - Server tools (web_search, web_fetch, code_execution) run on Anthropic's servers.
#   The response carries server_tool_use and *_tool_result blocks; you run nothing.
# - Anthropic-defined client tools (bash_20250124, text_editor_20250728) come with
#   a built-in schema, but Claude returns tool_use blocks and your code runs them.
# - Computer use is a client tool too: your code drives the screen and returns
#   screenshots. Claude Opus 5.5 on the Claude API takes computer_toolset_20260801.
# COST AND LATENCY: each web search is billed (about $10 per 1,000) on top of the
# tokens its results add; fetched pages add more tokens, and each call adds seconds.
# max_uses caps all of it. For your own systems, write custom tools (2C.08).
# Step 1: declare the web tools with a type and name only; no schema, no code to run.
CARRIERS = ["usps.com", "ups.com", "fedex.com"]
WEB_TOOLS = [
    {"type": "web_search_20260209", "name": "web_search", "max_uses": 3,  # at most 3 searches
     "allowed_domains": CARRIERS},  # BOUNDARY: only these sites are searched
    {"type": "web_fetch_20260209", "name": "web_fetch", "max_uses": 2,  # at most 2 fetches
     "allowed_domains": CARRIERS},  # and only pages on these sites
]
# Step 2: the code sandbox. Declared on its own: the _20260209 web tools already run
# code to filter results.
CODE_TOOLS = [{"type": "code_execution_20260521", "name": "code_execution"}]


# Shows what the server tools did; the blocks are already in the response.
def show_tool_activity(response: Message) -> None:
    """Print each server tool call and what came back from it."""
    # Step 4: the calls and their results are already in the response, side by side.
    for block in response.content:
        if block.type == "server_tool_use":  # Claude's call, e.g. a search query
            print(f"  {block.name}: {str(block.input)[:100]}")
        # Search results: a list of pages, or an error block.
        elif block.type == "web_search_tool_result":
            if isinstance(block.content, list):  # each result has a title and URL
                for result in block.content:
                    print(f"    found: {result.title} <{result.url}>")
            else:  # tool errors come back as result blocks, not exceptions
                print(f"    search error: {block.content.error_code}")
        # A fetched page, or why it couldn't be fetched.
        elif block.type == "web_fetch_tool_result":
            if block.content.type == "web_fetch_result":  # the page was fetched
                print(f"    fetched: {block.content.url}")
            else:
                print(f"    fetch error: {block.content.error_code}")
        # Code the sandbox ran: its exit code and output, on one line.
        elif block.type == "bash_code_execution_tool_result":
            result = block.content
            if result.type == "bash_code_execution_result":  # the code ran
                output = " | ".join(result.stdout.strip().splitlines())
                print(f"    exit {result.return_code}: {output[:200]}")
            else:  # the sandbox itself failed, e.g. a timeout
                print(f"    sandbox error: {result.error_code}")


# Sends one request with server tools, resuming it if the server pauses the turn.
def run(prompt: str, tools: list[dict], max_continuations: int = 3) -> Message:
    messages = [{"role": "user", "content": prompt}]
    for _ in range(max_continuations + 1):  # the first try plus a few resumes
        # Step 3: one call; Claude runs the tools on Anthropic's side within it.
        response = client.messages.create(
            model=MODEL, max_tokens=16000, tools=tools, messages=messages)
        # A refusal or a cut-off reply can't be resumed.
        if response.stop_reason in ("max_tokens", "refusal"):
            raise RuntimeError(f"stopped early: {response.stop_reason}")
        show_tool_activity(response)  # step 4
        if response.stop_reason != "pause_turn":
            return response  # the turn finished: this is the answer
        # Step 5, PAUSE_TURN: the server-side tool loop hit its iteration limit. Send
        # the turn back as it is (no "continue" message) and the server resumes it.
        print("  (pause_turn: resuming)")
        messages.append({"role": "assistant", "content": response.content})  # ↺ step 3
    raise RuntimeError("the turn was still paused after the last continuation")


# Prints the answer, the pages it cites, and the server-tool usage it was billed for.
def show_answer(response: Message) -> None:
    texts = [b for b in response.content if b.type == "text"]
    print("answer:", "".join(b.text for b in texts))  # Step 6
    # Step 7: web answers carry citations; keep one entry per cited URL.
    sources = {c.url: c.title for b in texts for c in (b.citations or [])
               if c.type == "web_search_result_location"}
    for url, title in sources.items():  # the pages the answer relies on
        print(f"  cited: {title} <{url}>")
    used = response.usage.server_tool_use  # Step 8: what this response was billed for
    if used:
        print(f"  billed: {used.web_search_requests} searches, "
              f"{used.web_fetch_requests} fetches")


# Two requests: one that needs the web, one that needs code.
if __name__ == "__main__":
    print("1. Web search + web fetch")
    # A question only live carrier pages can answer, so Claude searches and fetches.
    show_answer(run("We ship within the US. What are the carriers' published last "
                    "days to send a parcel by ground for delivery before December "
                    "25, 2026? Cite the pages.", WEB_TOOLS))

    print()
    print("2. Code execution")
    daily_orders = [42, 38, 45, 40, 97, 41, 39]  # day 5 is the outlier
    # Claude writes Python and runs it in Anthropic's sandbox; nothing runs locally.
    show_answer(run(f"Daily orders for the last 7 days: {daily_orders}. Use Python "
                    "to compute the mean and standard deviation, and list any day "
                    "more than 2 standard deviations from the mean.", CODE_TOOLS))
