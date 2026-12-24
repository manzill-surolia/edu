"""
The payout desk: hooks fix what comes back and stop what goes out.

Five hooks sit around the desk's tools, each with one job.
  - After a tool: dates and codes into one format, poor reasons to a list.
  - Before pay_out: no payout over the cap.

Run:
  python -m hooks.payout_desk          scripted replies, no key needed
  python -m hooks.payout_desk --live   real Claude (key in .env)
  (the same hooks in the Agent SDK: python -m hooks.sdk_desk)
"""

from __future__ import annotations

from backend import store
from hooks.desk_format import DeskFormat, day_from_iso, day_from_month_first, day_from_seconds
from hooks.payout_rules import PayoutCap, ReasonCheck
from hooks.run_hooks import Hook, HookedTools
from loop.agent_loop import Run, quiet, run_agent
from tools import payout_tools

JOB = """You work at the payout desk of Brightwater Insurance, a small insurer for homes and shops. The desk pays customers \
back who have paid the repair shop themselves. Each message names one claim. Its cover is already checked.

Pay the claim when all of this is true: its policy is active, the policy started on or before the day of the damage, and \
the last payout on the policy, if there is one, was before that day. A later payout can be for the same damage, so a person \
has to look at it. In every other case give the claim to a person.

Work on a claim once. Then say in one or two sentences where it went and why."""
SYSTEM = JOB + """

Every date you read is a day, YYYY-MM-DD, and every status is a word. cannot_read names a value that nobody could convert: \
give that claim to a person. A call can be refused. Then nothing has happened, and the answer says what to do instead."""


def desk_hooks(log=quiet) -> list[Hook]:
    # Step 1: Set up the desk's hook patterns: one job per hook, and a matcher that names its tool.
    #
    #   Five checks sit around the desk's tools: one stops payouts over the cap, three put each system's dates and codes into one format, one reads a payout's reason. The old version with one hook for the results of all tools also turned a reference number into a date: 1204004417 became 2008-02-26. And the Agent SDK runs the hooks that match a call side by side, so two rewrites of one result would not add up.
    #
    #   Good practice: give each hook one job and a matcher that names its tool, because all hooks that match a call run in parallel, and two rewrites of one result collide.
    #   Bad practice: one hook for the results of every tool, as in the old version: it also turned the reference number 1204004417 into the date 2008-02-26.
    #
    #   So each Hook(event, matcher, job, run, on_failure) names its event and its one tool, and no two hooks rewrite the same tool's result: desk_hooks(log) builds the list.
    return [
        # PayoutCap(log) runs before pay_out; on_failure="block" means a crash in it stops the payout instead of letting it through.
        Hook("PreToolUse", "pay_out", "no payout over the cap", PayoutCap(log), on_failure="block"),
        # DeskFormat(date_field, read_day, words, log) knows one system: the policy system writes Unix seconds and number codes.
        Hook("PostToolUse", "get_policy", "seconds to a day",
             DeskFormat("starts", day_from_seconds, {1: "active", 2: "on hold", 3: "ended"}, log)),
        # The claims system writes an ISO 8601 time in UTC, and codes in capitals.
        Hook("PostToolUse", "get_claim", "a UTC time to a day",
             DeskFormat("damage_date", day_from_iso, {"OPEN": "open", "PAID": "paid"}, log)),
        # The payout register writes the month first; may_be_none=True, because null there means that no payout was made.
        Hook("PostToolUse", "get_last_payout", "month first to a day",
             DeskFormat("last_payout", day_from_month_first, {"PD": "paid", "RV": "taken back"}, log, may_be_none=True)),
        # ReasonCheck(log) runs after pay_out and changes nothing; it only puts a poor reason on a list.
        Hook("PostToolUse", "pay_out", "a poor reason to a list", ReasonCheck(log)),
    ]


def request_for(claim_id: str) -> str:
    return f"Claim {claim_id} waits for its payout. Pay it or give it to a person."


def handle(client, claim_id: str, *, system: str = SYSTEM, hooks: list[Hook] | None = None, log=quiet) -> Run:
    """One claim from start to end, with today's hooks when none are given. A run without a decision goes to a person."""
    tools = HookedTools(payout_tools.call_tool, desk_hooks(log) if hooks is None else hooks, log)
    run = run_agent(client, request_for(claim_id), system=system, tools=payout_tools.TOOLS, call_tool=tools.call_tool)
    if store.outcome(claim_id) == "not decided":
        store.hand_over(claim_id, f"unfinished: {run.stopped_by}")
    return run


def main() -> None:
    from backend import raw_systems
    from claude_env import LIVE, get_client
    from demo.payout_queue import SCRIPT
    from explain import explained
    from hooks import old_hooks

    say = explained({
        1: "Each hook belongs to one tool and has one job, so it can be changed and tested alone.",
        2: "PostToolUse: the tool has run, and Claude hasn't read the result yet. Repair it here.",
        3: "Each hook knows how its system writes a date. The value alone doesn't show it.",
        4: "A code becomes a word, so Claude doesn't have to guess what it means.",
        5: "PreToolUse: the hook sees the amount before the money goes out, on every payout call.",
        6: "The reason goes back as the call's result. It names what Claude can do instead.",
        7: "A poor reason is no cause to stop a payout. A person only reads it once more.",
    })
    client = get_client(SCRIPT)

    def title(claim_id: str) -> None:
        claim = store.claim(claim_id)
        print(f"{claim_id}: {claim['customer']} paid ${claim['amount']:,.2f} for a {claim['what']}")

    title("CL-310")
    print(f"  policy system,   starts:       {raw_systems.policy('P-23')['starts']}\n"
          f"  claims system,   damage_date:  {raw_systems.claim('CL-310')['damage_date']}\n"
          f"  payout register, last_payout:  {raw_systems.last_payout('P-23')['last_payout']}")

    if not LIVE:  # the problem first: four earlier versions, on scripted replies
        print("\nBEFORE: four earlier versions of the desk")
        for mistake, version, claim_id in (
                ("\"ALWAYS convert every date\" stands only in the prompt", old_hooks.dates_in_the_prompt, "CL-310"),
                ("one hook for the results of all tools", old_hooks.one_for_all, "CL-310"),
                ("\"NEVER pay more than $2,500\" stands only in the prompt", old_hooks.cap_in_the_prompt, "CL-311"),
                ("the cap is checked after the tool has run", old_hooks.cap_too_late, "CL-311")):
            store.reset()
            did = version(client, claim_id)
            print(f"  {mistake}:\n    {did}\n    result: {store.outcome(claim_id)}")

    print("\nAFTER: five hooks around the same tools")
    for hook in desk_hooks():
        say(f"[1] {hook.event:<11} {hook.matcher:<15} {hook.job}")

    def show(claim_id: str, log=quiet) -> None:
        store.reset()
        print()
        title(claim_id)
        handle(client, claim_id, log=log)
        print(f"    result: {store.outcome(claim_id)}")

    def payout_steps(line: str) -> None:  # the look-ups print the same lines for every claim, so once is enough
        if line.startswith(("[5]", "[6]", "[7]")):
            say(line)

    show("CL-310", say)
    show("CL-311", payout_steps)
    show("CL-309", payout_steps)
    print("    review list: " + ("; ".join(r["why"] for r in store.REVIEWS) or "empty"))
    show("CL-312")


if __name__ == "__main__":
    main()
