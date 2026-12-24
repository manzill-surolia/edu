"""
The words Claude reads about find_callers.

Two descriptions, the server's instructions, and the tool's name.
  - mcp_server/server.py loads this file, so it imports nothing.
  - The server needs no agent and no key.
"""

# Step 3: Start from the vague one: minimal descriptions lead to unreliable selection among similar tools.
#
#   "Searches code for a function" is what Grep does too, so Claude has no reason to try a tool it doesn't know. It says nothing about aliases, about what to put in, or about what comes back.
#
#   Good practice: make a new tool's description say how it differs from the built-in tools, since Claude picks by description and won't try an unknown tool that sounds like Grep.
#   Bad practice: shipping VAGUE, "Searches code for a function.": Grep does that too, so Claude keeps choosing Grep and the new tool goes unused.
#
#   So this file keeps the five words the tool started with, to test them against a clear one: tools_with(description) in mcp_server/tool_descriptions.py.
# VAGUE is that first description, word for word.
VAGUE = "Searches code for a function."

# Step 4: Write MCP tool descriptions to explain capabilities and outputs in detail, and when Grep is the better tool.
#
#   Claude chooses a tool by its description alone. A good one gives the input formats, example queries, edge cases, and boundary explanations: what it finds, what goes in, what comes back, and where it stops.
#
#   Good practice: say in each tool description what it finds, its input with an example, what it returns, when to use another tool instead, and what it can't see.
#   Bad practice: leaving out the input, the result and the limits: Claude may call the tool the wrong way, or trust an empty result it should double-check.
#
#   So FIND_CALLERS says all of that in plain sentences, and mcp_server/server.py offers it as the find_callers tool: tools_with(description) in mcp_server/tool_descriptions.py tests it.
# FIND_CALLERS opens with what the tool finds, then the input and the result, each with an example.
FIND_CALLERS = (
    "Find every place a Python function is called, including calls through import aliases, re-exports and "
    "one-line wrapper functions. Input: the function's own name, e.g. shipping_fee. Returns file, line and "
    "the name used at each call, e.g. {\"file\": \"shop/labels.py\", \"line\": 6, \"called_as\": \"compat.calc\"}. "
    # Then when to use it instead of Grep, and when Grep is the right tool.
    "Use this instead of Grep for 'who calls X' or 'what breaks if I change X': Grep finds only the text X and "
    "misses renamed calls. For plain text, such as an error message or a comment, use Grep. "
    # Last, its edge case: what it can't see, and what to do then.
    "It lists calls only: a function stored in a dict or passed as a value is not a call. So when the list is "
    "empty or short, Grep the name too."
)

# What Claude Code shows Claude at the start of a session.
# The description comes only once Claude looks for the tool.
INSTRUCTIONS = ("Who calls what in Depot's Python code. Look for these tools, not Grep, "
                "when asked who calls a function or what breaks if it changes.")

CALLERS = "mcp__code-index__find_callers"  # the name the tool has in Claude Code and the Agent SDK
