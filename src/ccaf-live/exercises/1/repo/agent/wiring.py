"""
The agent's only way to the tools: the payment hook first, then the capped retries, then the server.

Every program that runs the agent takes its tools from here, so nobody can forget to add the hook.
"""

from __future__ import annotations

from hooks.payment_limit import guard
from mcp_server.errors import RetryCap
from mcp_server.server import call_tool


def agent_tools(log=lambda line: None):
    """A guarded call_tool(). Make one per request, because RetryCap counts the failed tries."""
    return guard(RetryCap(call_tool), log=log)
