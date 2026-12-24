"""
The Agent tool: the only way a coordinator starts a subagent.

Its `prompt` field is the only thing that reaches the subagent.
"""

from __future__ import annotations

from subagents.team import TEAM
from tools.schema import tool


def agent_tool(*names: str, **extra: dict) -> dict:
    """The Agent tool, written out.

    The Agent SDK has it built in, as Agent (older versions: Task).
    Written out, it shows that `prompt` is all that reaches the subagent.
    """
    who = " ".join(f"{n}: {TEAM[n].description}" for n in names)
    return tool("Agent",
                "Start a subagent. It sees ONLY the prompt you write here, not this conversation, and returns one "
                "final message. Independent subagents can be started in the same reply. Available: " + who,
                subagent_type={"type": "string", "enum": list(names)},
                description={"type": "string", "description": "3-5 words, for the log"},
                prompt={"type": "string", "description": "The whole task: goal, known facts, what to return"}, **extra)


def tool_result(call, content: str, failed: bool = False) -> dict:
    """The answer to one Agent call. The id ties it to the call."""
    return {"type": "tool_result", "tool_use_id": call.id, "content": content, "is_error": failed}
