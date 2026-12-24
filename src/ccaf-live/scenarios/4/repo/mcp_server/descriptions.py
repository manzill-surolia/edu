"""
The words Claude reads about find_callers.

Two descriptions, the server's instructions, and the tool's name.
  - mcp_server/server.py loads this file, so it imports nothing.
  - The server needs no agent and no key.
"""

# Step 3: Start from the vague description the tool first had.
#   Why: it shows why Claude picks Grep instead.
#   - "Searches code" is what Grep does too: no reason to try a new tool.
#   - It says nothing about aliases, the input or the result.
VAGUE = "Searches code for a function."

# Step 4: Write a description that says what the tool does and when.
#   Why: Claude chooses a tool by its description alone.
#   - What it finds, the input and the result, each with an example.
#   - When to use it instead of Grep, and when Grep is right.
#   - What the tool can't see.
FIND_CALLERS = (
    "Find every place a Python function is called, including calls through import aliases, re-exports and "
    "one-line wrapper functions. Input: the function's own name, e.g. shipping_fee. Returns file, line and "
    "the name used at each call, e.g. {\"file\": \"shop/labels.py\", \"line\": 6, \"called_as\": \"compat.calc\"}. "
    "Use this instead of Grep for 'who calls X' or 'what breaks if I change X': Grep finds only the text X and "
    "misses renamed calls. For plain text, such as an error message or a comment, use Grep. "
    "It lists calls only: a function stored in a dict or passed as a value is not a call. So when the list is "
    "empty or short, Grep the name too."
)

# What Claude Code shows Claude at the start of a session.
# The description comes only once Claude looks for the tool.
INSTRUCTIONS = ("Who calls what in Depot's Python code. Look for these tools, not Grep, "
                "when asked who calls a function or what breaks if it changes.")

CALLERS = "mcp__code-index__find_callers"  # the name the tool has in Claude Code and the Agent SDK
