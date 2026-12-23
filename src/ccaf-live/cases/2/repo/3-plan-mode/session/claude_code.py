"""
C2.3 · The same request in Claude Code's own plan mode, through the Claude Agent SDK

  python -m session.claude_code          prints what the SDK is given, no key needed
  python -m session.claude_code --live   real Claude Code plans, gets the developer's answers, and plans again

session/loop.py is a small copy of plan mode, so that you can see how it works. Here is the real one. permission_mode
"plan" lets Claude read. Everything else that needs a yes comes to decide(): a Write, and ExitPlanMode with the plan.
The run ends at the second plan, so no file of the shop is ever changed. The work is done on a copy in out/plan-mode/.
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
