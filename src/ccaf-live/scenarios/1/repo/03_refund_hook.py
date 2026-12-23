"""
S1.3 · A hook that stops a refund the rules don't allow
Scenario 1 · Customer Support Resolution Agent

WHAT THE EXAM TESTS
  - A rule that must hold every time (verify before a refund, a $500 limit) belongs in code. A prompt makes
    Claude likely to follow it, not certain.
  - PreToolUse runs before the tool and can deny the call. PostToolUse runs after it: too late to block, but
    the right place to record what really happened.
  - A denial says why and what to do instead, so the agent moves on to the allowed route.

EXAM TRAP
  Making the prompt stricter ("ALWAYS verify first!") or adding few-shot examples when some refunds skip
  verification. That lowers the rate; it doesn't close the hole. Money needs the hook.

RUN
  python 03_refund_hook.py          scripted replies, no key needed
  python 03_refund_hook.py --live   real Claude in the Claude Agent SDK, with these same hooks and tools
"""

from __future__ import annotations

from importlib import import_module

import backend
from claude_env import LIVE, MODEL, get_client, reply, require_key, text, tool_use
from support_agent import PREFIX, read_result, run_agent, short_name

mcp_server = import_module("02_mcp_server")  # the four tools; the file name starts with a digit, so no plain import
REFUND_LIMIT = 500.00  # dollars per order without a person


def deny(reason: str) -> dict:
    """The Agent SDK's answer format for "don't run this tool". Claude receives the reason as the tool's error."""
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": reason}}


class RefundGuard:
    """The rules for one conversation. `verified` is filled from tool results, never from what Claude says."""

    def __init__(self, log=print):
        self.verified: set[str] = set()
        self.denied: list[dict] = []
        self.log = log

    def before_tool(self, event: dict) -> dict:
        name, args = short_name(event["tool_name"]), event["tool_input"]
        if name not in ("lookup_order", "process_refund"):
            return {}  # no opinion: the call goes ahead

        # Step 1: The order must belong to a customer get_customer has verified in THIS conversation. A
        # customer number in the message, or one Claude is sure about, is not proof of who is writing. In this
        # demo an email match counts as verified; a real shop would also check that the person controls that
        # address, for example with a login or a one-time code.
        order = backend.ORDERS.get(args.get("order_id"))
        if not self.verified or (order and order["customer_id"] not in self.verified):
            self.log(f"[1] {name} {args.get('order_id')}: DENIED, customer not verified")
            return deny("The owner of this order is not verified in this conversation. Call get_customer with the "
                        "email the customer gave, then try again. Never act on another customer's order.")
        if name == "lookup_order":
            return {}

        # Step 3: Above the limit a person decides. Earlier refunds of the order count too, so two refunds
        # of $400 don't slip through. The reason names the allowed route: escalate_to_human.
        before = sum(r["amount"] for r in backend.REFUNDS if r["order_id"] == args["order_id"])
        if before + args["amount"] > REFUND_LIMIT:
            self.denied.append({"order_id": args["order_id"], "amount": args["amount"], "rule": f"over ${REFUND_LIMIT:.0f}"})
            self.log(f"[3] {name} {args['order_id']} ${args['amount']:.2f}: DENIED, over ${REFUND_LIMIT:.0f}")
            return deny(f"Refunds over ${REFUND_LIMIT:.0f} per order need a person. Do not split the amount. Call "
                        "escalate_to_human with the order and the amount, and tell the customer.")

        # Step 4: Inside the rules the hook has no opinion, and {} lets the call go ahead as usual.
        self.log(f"[4] {name} {args['order_id']} ${args['amount']:.2f}: allowed")
        return {}

    def after_tool(self, event: dict) -> dict:
        # Step 2: Record who is verified from the tool's result, after it ran. Only one match by email
        # counts; a name can belong to several people.
        found = read_result(event["tool_response"])
        if short_name(event["tool_name"]) == "get_customer" and found.get("matched_by") == "email" and len(found["matches"]) == 1:
            self.verified.add(found["matches"][0]["customer_id"])
            self.log(f"[2] verified: {found['matches'][0]['customer_id']}")
        return {}


SYSTEM = "You are a support agent. Verify the customer first, then resolve the request. Be brief."
MESSAGE = ("Customer number C-501, asha@example.com. The lamp A-1001 arrived broken and the chair A-1002 "
           "wobbles. Please refund both.")
# Scripted Claude skips verification in the first round, the way a prompt-only agent sometimes would.
SCRIPT = [
    reply("tool_use", tool_use("t1", "process_refund", {"customer_id": "C-501", "order_id": "A-1001", "amount": 47.5})),
    reply("tool_use", tool_use("t2", "get_customer", {"email": "asha@example.com", "name": None})),
    reply("tool_use", tool_use("t3", "process_refund", {"customer_id": "C-501", "order_id": "A-1001", "amount": 47.5}),
          tool_use("t4", "process_refund", {"customer_id": "C-501", "order_id": "A-1002", "amount": 780.0})),
    reply("tool_use", tool_use("t5", "escalate_to_human", {
        "customer_id": "C-501", "reason": "Refund over the $500 limit",
        "summary": "Chair A-1002 ($780.00) wobbles and the customer wants a full refund. Lamp A-1001 is already refunded."})),
    reply("end_turn", text("Your lamp is refunded ($47.50). The chair refund of $780.00 needs a colleague's approval: ticket H-001.")),
]


async def run_in_sdk(guard: RefundGuard) -> str:
    """The same tools and rules in the Claude Agent SDK, which runs the loop itself."""
    from claude_agent_sdk import ClaudeAgentOptions, HookMatcher, ResultMessage, create_sdk_mcp_server, query, tool

    def as_sdk_tool(t: dict):
        async def handler(args: dict) -> dict:
            result = mcp_server.call_tool(t["name"], args)
            return {"content": result["content"], "is_error": result["isError"]}
        return tool(t["name"], t["description"], t["input_schema"])(handler)

    async def pre(event, tool_use_id, context):
        return guard.before_tool(event)

    async def post(event, tool_use_id, context):
        return guard.after_tool(event)

    tools = mcp_server.TOOLS
    options = ClaudeAgentOptions(
        model=MODEL, system_prompt=SYSTEM, max_turns=12,
        tools=[], setting_sources=[],  # no built-in tools, and none of your own Claude Code settings
        mcp_servers={"support": create_sdk_mcp_server("support", tools=[as_sdk_tool(t) for t in tools])},
        allowed_tools=[PREFIX + t["name"] for t in tools],  # run without asking; a hook's deny still wins
        # If the guard itself crashes, on_failure="block" stops the call. The default would let it through.
        hooks={"PreToolUse": [HookMatcher(matcher=f"{PREFIX}(lookup_order|process_refund)", hooks=[pre], on_failure="block")],
               "PostToolUse": [HookMatcher(matcher=f"{PREFIX}get_customer", hooks=[post])]})
    answer = "[no result]"
    async for message in query(prompt=MESSAGE, options=options):
        if isinstance(message, ResultMessage):
            answer = message.result or f"[stopped: {message.subtype}]"
    return answer


def main() -> None:
    backend.reset()
    guard = RefundGuard()
    print(f"customer: {MESSAGE}")
    if LIVE:
        import asyncio
        require_key()
        answer = asyncio.run(run_in_sdk(guard))
    else:
        answer = run_agent(get_client(SCRIPT), MESSAGE, system=SYSTEM, tools=mcp_server.TOOLS, call_tool=mcp_server.call_tool,
                           before_tool=guard.before_tool, after_tool=guard.after_tool).answer

    # Step 5: Look at what the backend holds, not at what the agent says it did. A denied refund left no
    # trace here, and the chair is waiting for a person.
    print(f"[5] refunds paid: {[(r['order_id'], r['amount']) for r in backend.REFUNDS]}")
    print(f"[5] handed over:  {[(t['ticket_id'], t['reason']) for t in backend.ESCALATIONS]}")
    print(f"answer: {answer}")


if __name__ == "__main__":
    main()
