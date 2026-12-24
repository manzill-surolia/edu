"""
The words Claude reads about find_callers.

Two descriptions, the server's instructions, and the tool's name.
  - mcp_server/server.py loads this file, so it imports nothing.
  - The server needs no agent and no key.
"""

#   Good practice: make a new tool's description say how it differs from the built-in tools, since the model picks by description and won't try an unknown tool that sounds like Grep.

#   Bad practice: shipping VAGUE, "Searches code for a function.": Grep does that too, so the model keeps choosing Grep and the new tool goes unused.

# Step 3:

# VAGUE is the short description: it says only what Grep could say too, so the model has no reason to pick this tool.
VAGUE = "Searches code for a function."

#   Good practice: say in each tool description what it finds, its input with an example, what it returns, when to use another tool instead, and what it can't see.

#   Bad practice: leaving out the input, the result and the limits: the model may call the tool the wrong way, or trust an empty result it should double-check.

# Step 4:

# FIND_CALLERS is the clear description (Python joins the strings into one): what it finds, its input and result, when to use it instead of Grep and when not, and what it can't see.
FIND_CALLERS = (
    "Find every place a Python function is called, including calls through import aliases, re-exports and "
    "one-line wrapper functions. Input: the function's own name, e.g. shipping_fee. Returns file, line and "
    "the name used at each call, e.g. {\"file\": \"shop/labels.py\", \"line\": 6, \"called_as\": \"compat.calc\"}. "
    "Use this instead of Grep for 'who calls X' or 'what breaks if I change X': Grep finds only the text X and "
    "misses renamed calls. For plain text, such as an error message or a comment, use Grep. "
    "It lists calls only: a function stored in a dict or passed as a value is not a call. So when the list is "
    "empty or short, Grep the name too."
)

# INSTRUCTIONS are the server's words Claude Code shows the model at the start of a session; the tool's description comes only once the model looks for the tool.
INSTRUCTIONS = ("Who calls what in Depot's Python code. Look for these tools, not Grep, "
                "when asked who calls a function or what breaks if it changes.")

# CALLERS is the name the tool has in Claude Code and the Agent SDK: mcp__, the server's name, __, the tool's name.
CALLERS = "mcp__code-index__find_callers"
