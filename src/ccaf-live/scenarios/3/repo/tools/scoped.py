"""
S3.3 · Each subagent gets its own tools, plus one narrow check
Domain 2 · Tool Design & MCP Integration (18%)

WHAT THE EXAM TESTS
  - Give a subagent only the tools its role needs: 4-5, not 18. More
    tools make it choose worse, and with tools from another role it
    tends to use them, such as a synthesis agent that starts searching
    the web.
  - Replace a general tool with a narrow one: load_document instead of
    fetch_url. Here, read_document opens only the files it knows.
  - When a role often needs one small thing from another role, give it a
    narrow tool for that: verify_fact. Anything bigger goes back to the
    coordinator.
  - tool_choice: "auto" lets Claude answer in text, "any" makes it call
    some tool, {"type": "tool", "name": ...} makes it call that one
    first. Most current models refuse the last two with a 400 error: use
    auto and strict tools there.

KEY IDEAS
  - Most checks are small. They stay inside synthesis; the few big ones
    take the long way round.
  - In the Agent SDK a subagent's list is AgentDefinition.tools. Exam
    answer for the coordinator: its allowedTools must include "Task".
    Today allowedTools only pre-approves calls.
  - Distractor: "give synthesis all the web search tools". Wrong: it
    breaks the role, and more tools make every choice between them less
    reliable.
  - Distractor: "collect all checks and send them to the coordinator in
    one batch at the end". Wrong: later conclusions build on facts not
    checked yet.
  - Distractor: "tell synthesis in its prompt not to search". Wrong: a
    prompt makes it unlikely. A tool that isn't on the list can't be
    called.

RUN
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

# Step 2: One list per role. A tool that is not on the list is never sent to that subagent, so Claude
# doesn't know it exists; call_tool below also refuses it, in case a call arrives anyway.
TOOLS_FOR = {
    "web-search": ["search_web"],
    "document-analysis": ["read_document"],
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
    from demo.terminal import show
    from subagents.runner import AgentStopped
    from subagents.synthesis import check_and_draft

    show(f"[1] verify_fact takes only: {', '.join(VERIFY_FACT['input_schema']['properties'])}")
    for role, names in TOOLS_FOR.items():
        show(f"[2] {role}: {', '.join(names) or 'no tools'}")
    refused = call_tool("search_web", {"query": "tree cooling"}, allowed=TOOLS_FOR["synthesis"])
    show(f"[2] if synthesis asked for search_web: {json.loads(refused['content'])['message']}")

    client = get_client(copied_number.SCRIPT)
    try:
        draft, checks = check_and_draft(client, copied_number.QUESTION, copied_number.FINDINGS, log=show)
        more_checks = follow_up(client, copied_number.QUESTION, draft, log=show)[1]
    except AgentStopped as exc:
        print(f"[stopped early: {exc}]")
        return
    trips = len(draft["open_questions"])
    show(f"trips through the coordinator: {trips}; with every check sent that way: {trips + checks + more_checks}")


if __name__ == "__main__":
    main()
