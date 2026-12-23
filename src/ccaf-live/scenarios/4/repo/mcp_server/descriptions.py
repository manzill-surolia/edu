"""
S4.4 · The words Claude reads about find_callers: two descriptions, the server's instructions, the tool's name

mcp_server/server.py loads this file, so it imports nothing: the server needs no agent and no key.
"""

# Step 3: The description the tool started with. "Searches code" is what Grep does too, so there is no
# reason to prefer an unknown tool. It says nothing about aliases, the input or the result.
VAGUE = "Searches code for a function."

# Step 4: The description it has now: what it finds, the input with an example, the result with an example,
# when to use it instead of Grep, when Grep is the right one, and what the tool can't see.
FIND_CALLERS = (
    "Find every place a Python function is called, including calls through import aliases, re-exports and "
    "one-line wrapper functions. Input: the function's own name, e.g. shipping_fee. Returns file, line and "
    "the name used at each call, e.g. {\"file\": \"shop/labels.py\", \"line\": 6, \"called_as\": \"compat.calc\"}. "
    "Use this instead of Grep for 'who calls X' or 'what breaks if I change X': Grep finds only the text X and "
    "misses renamed calls. For plain text, such as an error message or a comment, use Grep. "
    "It lists calls only: a function stored in a dict or passed as a value is not a call. So when the list is "
    "empty or short, Grep the name too."
)

# What Claude Code shows Claude at the start of a session. The description comes only once Claude looks for the tool.
INSTRUCTIONS = ("Who calls what in Depot's Python code. Look for these tools, not Grep, "
                "when asked who calls a function or what breaks if it changes.")

CALLERS = "mcp__code-index__find_callers"  # the name the tool has in Claude Code and the Agent SDK
