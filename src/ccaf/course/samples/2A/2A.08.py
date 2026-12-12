"""2A.08 · Tool Scoping per Agent — Why Less Is More

Problem: Giving every agent the full set of shop tools costs tokens on every
request, leaves more chances for a wrong pick, and puts dangerous tools such as
issue_refund, which moves money, within reach of a triage agent that should only
look things up.

Solution: One registry holds every shop tool; each agent gets an allowlist and
sees only those, and run_tool checks the allowlist again as a second guard.
Fewer tools cost fewer tokens per request, leave fewer wrong picks, and keep
dangerous tools out of reach. count_tokens compares the full registry with each
scoped set, then the read-only triage agent gets a refund request it cannot do.

Flow:
  Scope:   one tool registry -> allowlist per agent -> agent sees only those
  Measure: tokens with no tools -> extra tokens per tool set
  Guard:   allowlist checked again -> run, or refuse the call
  Triage:  refund request -> read-only lookups -> passed to refunds team

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json encodes tool results and prints tool inputs.
import json

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model to call, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()

# A one-order stand-in database for the lookups.
ORDERS = {"A-1001": {"email": "jo@example.com", "total": 59.0, "status": "delivered"}}


# Builds one strict tool definition. Each keyword argument becomes a required
# string input, with its value as that input's description.
def tool(name: str, description: str, **params: str) -> dict:
    return {
        "name": name, "description": description, "strict": True,
        # The inputs: one required string per keyword argument, nothing else.
        "input_schema": {
            "type": "object",
            "properties": {p: {"type": "string", "description": d}
                           for p, d in params.items()},  # one per parameter
            "required": list(params),  # all of them
            "additionalProperties": False,  # reject any extra keys
        },
    }


# Step 1: ONE REGISTRY of every shop tool, keyed by name. Some only read; others
# change orders, move money or contact the customer.
REGISTRY = {t["name"]: t for t in [
    tool("get_order", "Look up an order: items, total and status.",
         order_id="e.g. A-1001"),  # read
    tool("search_orders", "List order ids for a customer email.",
         customer_email="e.g. jo@example.com"),  # read
    tool("check_stock", "Units on hand and restock date for a SKU.", sku="e.g. SKU-7"),  # read
    tool("issue_refund", "Refund an order in full. Moves money: refunds agent only.",
         order_id="e.g. A-1001", reason="why the customer wants a refund"),  # moves money
    tool("cancel_order", "Cancel an order that has not shipped.",
         order_id="e.g. A-1001"),  # changes an order
    tool("update_address", "Change the delivery address of an unshipped order.",
         order_id="e.g. A-1001", address="full new address"),  # changes an order
    tool("send_email", "Email the customer.", to="address", body="plain text"),  # sends mail
]}

# Step 2 (ALLOWLISTS): the least each agent needs to do its job.
AGENT_TOOLS = {
    "triage": ["get_order", "search_orders", "check_stock"],  # read-only
    "refunds": ["get_order", "search_orders", "issue_refund"],  # can move money
}
# Each agent's system prompt matches its scope: triage knows to hand refunds on.
SYSTEM = {
    "triage": "You triage shop support requests. You can look things up but not "
              "change anything. If a request needs a refund, say it goes to the "
              "refunds team, with the facts you found.",  # the hand-off rule
    "refunds": "You handle refunds for the shop, within policy.",
}


# Step 3: the tools one agent is sent, only the names on its allowlist.
def tools_for(agent: str) -> list[dict]:
    return [REGISTRY[name] for name in AGENT_TOOLS[agent]]


# Counts the input tokens of one sample request sent with a given tool set.
# Tool definitions are part of the input, so every extra tool costs tokens.
def tokens(tools: list[dict]) -> int:
    messages = [{"role": "user", "content": "Refund A-1001, it arrived broken."}]
    kwargs = {"tools": tools} if tools else {}  # no tools: leave the parameter out
    return client.messages.count_tokens(
        model=MODEL, messages=messages, **kwargs).input_tokens


# Runs a tool call for one agent. Fake results: the known order, or a refund that
# succeeds; anything else is an error result.
def run_tool(agent: str, name: str, args: dict) -> tuple[str, bool]:
    # Step 6: check the allowlist again before running anything.
    if name not in AGENT_TOOLS[agent]:  # second guard: never trust the call alone
        return f"{name} is not available to the {agent} agent.", True  # Step 7: refuse
    # Step 7: run it. get_order finds the one known order.
    if name == "get_order" and args.get("order_id") in ORDERS:
        return json.dumps(ORDERS[args["order_id"]]), False
    if name == "issue_refund":
        return f"Refunded {args.get('order_id')}.", False  # only the refunds agent gets here
    return f"No result for {name}({args}).", True  # anything else: an error result


# The agent loop for one agent: its own system prompt and only its own tools.
def run_agent(agent: str, request: str, max_turns: int = 5) -> str:
    messages = [{"role": "user", "content": request}]  # the history starts with the request
    for _ in range(max_turns):  # bounded, so it can't run forever
        # Claude sees only this agent's tools (step 3), so out-of-scope tools can't be picked.
        response = client.messages.create(
            model=MODEL, max_tokens=16000, system=SYSTEM[agent],
            tools=tools_for(agent), messages=messages,  # scoped tools only
        )
        messages.append({"role": "assistant", "content": response.content})  # keep its turn
        # A cut-off or refused turn can't be trusted to continue.
        if response.stop_reason in ("max_tokens", "refusal"):
            raise RuntimeError(f"stopped early: {response.stop_reason}")
        # No tool call: Claude has its answer (for triage, step 10: hand the refund on).
        if response.stop_reason != "tool_use":
            return "".join(b.text for b in response.content if b.type == "text")
        # Run each tool call through the guard and collect one result per call.
        results = []
        for block in response.content:
            if block.type == "tool_use":
                output, failed = run_tool(agent, block.name, block.input)  # Steps 6-7
                print(f"  [{agent}] {block.name}({json.dumps(block.input)})"
                      f" -> {output}")
                # Package the result; tool_use_id ties it to its call.
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": output, "is_error": failed})
        messages.append({"role": "user", "content": results})  # the next turn sees them
    raise RuntimeError(f"no answer after {max_turns} turns")


# Compare the token cost of each tool set, then give the triage agent a refund.
if __name__ == "__main__":
    base = tokens([])  # Step 4: the request alone, with no tools
    print(f"input tokens with no tools: {base}")
    # Step 5: the extra input tokens each tool set adds to every request.
    for label, tools in [("all tools", list(REGISTRY.values())),
                         ("triage", tools_for("triage")),  # read-only scope
                         ("refunds", tools_for("refunds"))]:
        print(f"  {label:10} {len(tools)} tools  +{tokens(tools) - base} tokens")
    # Steps 8-10: a refund request to an agent that can't refund. It can look the
    # order up (step 9), but should say the refunds team takes it (step 10).
    print("\ntriage agent can call:", ", ".join(AGENT_TOOLS["triage"]))
    print(run_agent("triage", "Refund order A-1001 in full, it arrived broken."))
