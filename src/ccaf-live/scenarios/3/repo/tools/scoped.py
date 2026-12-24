"""
Each subagent gets its own tools, plus one narrow check.

One list of tools per role; a tool off the list is never sent.
  - Synthesis can't search, but can check a value with verify_fact.
  - New research goes back through the coordinator.

Run:
  python -m tools.scoped          scripted replies, no key needed
  python -m tools.scoped --live   real Claude (key in .env)
"""

from __future__ import annotations

import json

from tools.errors import SearchLog, ToolError
from tools.read_document import READ_DOCUMENT, read_document
from tools.search_web import SEARCH_WEB, search_web
from tools.verify_fact import VERIFY_FACT, verify_fact

# name -> (what Claude sees, the function that runs)
TOOLBOX = {
    "search_web": (SEARCH_WEB, search_web),
    "read_document": (READ_DOCUMENT, read_document),
    "verify_fact": (VERIFY_FACT, verify_fact),
}

# Step 2: Give specialized subagents scoped tool access, restricting each subagent's tool set to those relevant to its role.
#
#   A synthesis subagent that had search_web could start searching the web instead of combining the findings it was given, and every extra tool is one more choice that can go wrong; the report writer needs no tool at all.
#
#   Good practice: give each subagent only the tools its role needs, and refuse in code a call to any other: with fewer tools, Claude picks the right one more reliably.
#   Bad practice: handing every subagent the full toolbox "in case it helps": agents drift into each other's jobs, and Claude picks the wrong tool more often.
#
#   So TOOLS_FOR holds one short list per role: definitions(names, toolbox) sends only the tools on it, and call_tool(name, args, allowed, toolbox) refuses any other.
TOOLS_FOR = {
    # web-search and document-analysis each get the one tool that fetches their kind of source.
    "web-search": ["search_web"],
    "document-analysis": ["read_document"],
    # synthesis gets only the narrow verify_fact, and report-writer writes from its prompt alone, with no tool.
    "synthesis": ["verify_fact"],
    "report-writer": [],
}


def with_log(searches: SearchLog) -> dict:
    """The same tools, but search_web records what was found, what was empty and what was never answered."""
    return {**TOOLBOX, "search_web": (SEARCH_WEB, searches.search)}


def definitions(names: list[str], toolbox: dict = TOOLBOX) -> list[dict]:
    return [toolbox[name][0] for name in names]


def call_tool(name: str, args: dict, allowed: list[str], toolbox: dict = TOOLBOX) -> dict:
    """Run a tool, if it is on this subagent's list. A failure becomes a result Claude can read."""
    try:
        if name not in allowed:
            raise ToolError(errorCategory="permission", isRetryable=False,
                            message=f"{name} is not available to this agent")
        definition, function = toolbox[name]
        fields = definition["input_schema"]["required"]
        if set(args) != set(fields):  # an MCP client may not hold Claude to the schema
            raise ToolError(errorCategory="validation", isRetryable=False,
                            message=f"{name} needs exactly: {', '.join(fields)}")
        output, failed = function(**args), False
    except ToolError as exc:
        output, failed = exc.info, True
    return {"content": json.dumps(output, ensure_ascii=False), "is_error": failed}


def run_tool(block, allowed: list[str], toolbox: dict = TOOLBOX) -> dict:
    """The answer to one tool_use block. The id ties it to the call."""
    return {"type": "tool_result", "tool_use_id": block.id, **call_tool(block.name, block.input, allowed, toolbox)}


def main() -> None:
    from claude_env import get_client
    from coordinator.follow_up import follow_up
    from demo import copied_number
    from demo.terminal import narrow
    from explain import explained
    from subagents.runner import AgentStopped
    from subagents.synthesis import check_and_draft

    say = narrow(explained({
        1: "This tool checks one value in one known source. It has no search field, so it can't go looking for something new.",
        2: "Each role has its own list of tools. Claude never sees a tool that isn't on it, and code refuses the call as well.",
        3: "Synthesis combines the findings and checks its numbers itself. Such small checks don't need the coordinator.",
        4: "What a quick check can't settle comes back as an open question in its own field, so synthesis doesn't have to guess.",
        5: "This needs new research, so the coordinator gives it to web-search. Synthesis never gets the search tool itself.",
        6: "A subagent remembers nothing of its first run. So its own draft goes into the new prompt, next to the answers.",
    }))
    say(f"[1] verify_fact takes only: {', '.join(VERIFY_FACT['input_schema']['properties'])}")
    for role, names in TOOLS_FOR.items():
        say(f"[2] {role}: {', '.join(names) or 'no tools'}")
    refused = call_tool("search_web", {"query": "tree cooling"}, allowed=TOOLS_FOR["synthesis"])
    say(f"[2] if synthesis asked for search_web: {json.loads(refused['content'])['message']}")

    client = get_client(copied_number.SCRIPT)
    try:
        draft, checks = check_and_draft(client, copied_number.QUESTION, copied_number.FINDINGS, log=say)
        more_checks = follow_up(client, copied_number.QUESTION, draft, log=say)[1]
    except AgentStopped as exc:
        print(f"[stopped early: {exc}]")
        return
    trips = len(draft["open_questions"])
    say(f"trips through the coordinator: {trips}; with every check sent that way: {trips + checks + more_checks}")


if __name__ == "__main__":
    main()
