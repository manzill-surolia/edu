"""For mcp_server/tool_descriptions.py: two questions, each with the tool that fits it, asked with both descriptions.

The choices are scripted: they show how the comparison works, not how Claude behaves. Run --live for that."""

from claude_env import reply, tool_use
from mcp_server.descriptions import CALLERS

FUNCTION = "shipping_fee"
QUESTIONS = [
    ("Who calls shipping_fee? We want to change it.", CALLERS),
    ("Which file has the comment 'never put back'?", "Grep"),  # a better description must not take over everything
]
SCRIPT = [
    # with the vague description
    reply("tool_use", tool_use("t1", "Grep", {"pattern": "shipping_fee"})),
    reply("tool_use", tool_use("t2", "Grep", {"pattern": "never put back"})),
    # with the clear one
    reply("tool_use", tool_use("t3", CALLERS, {"function": "shipping_fee"})),
    reply("tool_use", tool_use("t4", "Grep", {"pattern": "never put back"})),
]
