"""
The same request in Claude Code's own plan mode, via the Agent SDK.

session/loop.py is a small copy of plan mode; this is the real one.
  - permission_mode "plan" lets Claude read.
  - Anything that needs a yes comes to decide(): a Write, ExitPlanMode.
  - The run stops at the second plan, so no file of the shop changes;
    the work is on a copy in out/plan-mode/.

Run:
  python -m session.claude_code          what the SDK is given, no key
  python -m session.claude_code --live   real Claude Code plans twice
"""

from __future__ import annotations

from choose.survey import PROJECT, load_shop
from claude_env import LIVE, MODEL, require_key

TOOLS = ["Read", "Glob", "Grep", "Write", "ExitPlanMode"]  # no Bash: a shell command could change files while it plans
SETTINGS = '{"plansDirectory": "./plans"}'  # where the plan file goes; without it, ~/.claude/plans/


async def _plan(folder, request: str, answers: str) -> list[str]:
    """The plans that Claude Code presented, as Markdown."""
    from claude_agent_sdk import ClaudeAgentOptions, ClaudeSDKClient, PermissionResultDeny, ResultMessage

    plans: list[str] = []

    async def decide(tool: str, args: dict, context) -> PermissionResultDeny:
        if tool != "ExitPlanMode":
            return PermissionResultDeny(message="Not before a plan is approved.")
        plans.append(str(args.get("plan") or ""))
        if len(plans) == 1:  # a no with a reason keeps the session in plan mode
            return PermissionResultDeny(message=f"Not approved yet.\n{answers}\nChange the plan and present it again.")
        return PermissionResultDeny(message="Stop here.", interrupt=True)

    options = ClaudeAgentOptions(
        model=MODEL, cwd=str(folder), permission_mode="plan", tools=TOOLS, can_use_tool=decide, max_turns=60,
        setting_sources=["project"], settings=SETTINGS)  # "project" loads CLAUDE.md, and none of your own settings
    async with ClaudeSDKClient(options) as client:
        await client.query(request)
        async for message in client.receive_response():
            if isinstance(message, ResultMessage) and len(plans) < 2:
                print(f"[ended early: {message.subtype}]")
    return plans


def main() -> None:
    from demo.migration_session import ANSWERS, START
    from session.save_copy import save

    print(f"permission_mode: plan\ntools: {', '.join(TOOLS)}\nsettings: {SETTINGS}\nrequest: {START}")
    if LIVE:
        import asyncio

        require_key()
        shop = load_shop()
        folder = PROJECT / save(shop, "plan-mode")
        plans = asyncio.run(_plan(folder, START, ANSWERS))
        for n, plan in enumerate(plans, 1):
            print(f"\n===== plan {n} =====\n{plan}")
        changed = [name for name, text in shop.items() if (folder / name).read_text(encoding="utf-8") != text]
        print(f"\nplans: {len(plans)}. Files of the shop changed: {len(changed)}")


if __name__ == "__main__":
    main()
