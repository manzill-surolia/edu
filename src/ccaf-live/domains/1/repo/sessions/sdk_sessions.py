"""
The same claim in the Claude Agent SDK, which saves, resumes and forks.

  python -m sessions.sdk_sessions          each way's option, no key
  python -m sessions.sdk_sessions --live   real Claude: one session,
                                           resumed once, forked twice
                                           (claude-agent-sdk, key in .env)

The SDK writes every message to a file under ~/.claude/projects/.
  - It gives the session an id.
  - It doesn't know our folder: comparing versions stays our job
    (sessions/way_on.py).
Pass the same tools and system prompt every time:
  - the tools are not taken from the saved session;
  - its messages were written for this prompt.
sdk_options() shows fork_session for creating independent branches
from a shared analysis baseline to explore divergent approaches:
resume=session_id with fork_session=True.
"""

from __future__ import annotations

from backend import store
from claude_env import LIVE, MODEL, require_key
from sessions.long_claim import NAME, START, SYSTEM, LongClaim, replaced_note, settle
from sessions.saved_sessions import Session
from sessions.way_on import FORK, FRESH, NAME_CHANGES, RESUME
from subagents.sdk_team import SERVER, full_name
from tools import folder_tools
from tools.folder_tools import WAYS


# sdk_options(): what a way to go on is in ClaudeAgentOptions.
#   def sdk_options(...)  makes a function; work() below calls it as
#                         **sdk_options(FORK, first)
#   way: str              input: the way to go on, such as FORK ("fork")
#   session_id: str       input: the id the SDK gave the saved session
#   -> dict               returns the fields to set; for a fork
#                         {"resume": session_id, "fork_session": True}
def sdk_options(way: str, session_id: str) -> dict:
    # A fresh session resumes nothing, so we return {}, an empty dict: no field is set.
    if way == FRESH:
        return {}

    # Every other way resumes the saved session; a fork also gets an id of its own, as claude --resume cl-313 --fork-session does in Claude Code.
    #   {"resume": session_id}      the field that every resume needs
    #   a | b                       a new dict with the keys of both
    #   {"fork_session": True}      the extra field that makes it a fork
    #   ... if way == FORK else {}  for a fork only; else {} adds nothing
    return {"resume": session_id} | ({"fork_session": True} if way == FORK else {})


def build_options(desk: LongClaim, session: Session, **how):
    from claude_agent_sdk import ClaudeAgentOptions, create_sdk_mcp_server, tool

    def as_sdk_tool(t: dict):
        async def handler(args: dict) -> dict:
            result = desk.run_tool(session, t["name"], args)
            return {"content": result["content"], "is_error": result["isError"]}
        return tool(t["name"], t["description"], t["input_schema"])(handler)

    return ClaudeAgentOptions(
        model=MODEL, system_prompt=SYSTEM, max_turns=12,
        tools=[], setting_sources=[],  # no built-in tools, and none of your own Claude Code settings
        mcp_servers={SERVER: create_sdk_mcp_server(SERVER, tools=[as_sdk_tool(t) for t in folder_tools.TOOLS])},
        allowed_tools=[full_name(t["name"]) for t in folder_tools.TOOLS], permission_mode="dontAsk", **how)


async def ask(desk: LongClaim, session: Session, message: str, **how) -> tuple[str, str]:
    """One message. Returns the id under which the SDK has saved the session, and the answer."""
    from claude_agent_sdk import ResultMessage, query

    session_id, answer = "", "[no result]"
    async for m in query(prompt=message, options=build_options(desk, session, **how)):
        if isinstance(m, ResultMessage):
            session_id, answer = m.session_id, m.result or f"[no answer: {m.subtype}]"
    return session_id, answer


async def work(question: str) -> None:
    desk, monday = LongClaim(client=None), Session(NAME)  # the SDK calls the model; the desk keeps versions and findings
    first, _ = await ask(desk, monday, START)
    print(f"new session: {first}")
    same, answer = await ask(desk, monday, question, **sdk_options(RESUME, first))
    print(f"resumed: {same}, the same id: {same == first}\n  {answer}")
    desk.saved.save(monday)
    for way in WAYS:
        branch = desk.saved.fork(monday.name, f"{monday.name}-{way}")
        forked, answer = await ask(desk, branch, settle(way), **sdk_options(FORK, first))
        print(f"forked for {way}: {forked}, an id of its own: {forked != first}\n  {answer}")


def main() -> None:
    if not LIVE:
        with_it = {RESUME: "the question as the prompt", NAME_CHANGES: f"\"{replaced_note(['STATEMENT'])}\"",
                   FRESH: "the summary as the prompt", FORK: "one approach as the prompt"}
        for way, prompt in with_it.items():
            options = ", ".join(f"{k}={v!r}" for k, v in sdk_options(way, "<session id>").items())
            print(f"{way}\n  ClaudeAgentOptions({options}{', ' * bool(options)}...)\n  {prompt}")
        return
    import asyncio

    from claude_agent_sdk import ClaudeSDKError

    from demo.claim_days import QUESTION

    require_key()
    store.reset()
    try:
        asyncio.run(work(QUESTION))
    except ClaudeSDKError as problem:  # for example the turn limit or a refused request
        print(f"[stopped early: {problem}]")
    for p in store.PROPOSALS:
        print(f"{p['session']}: {p['way']}, ${p['total']:,.2f}")


if __name__ == "__main__":
    main()
