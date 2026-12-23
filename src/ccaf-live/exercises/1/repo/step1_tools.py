"""
E1.1 · Four MCP tools, two of them easy to confuse
Exercise 1 · Build a Multi-Tool Agent with Escalation Logic

WHAT THE EXAM TESTS
  - Claude picks a tool from its description, so the description is where a wrong choice gets fixed.
  - A good one says what the tool does, what it takes, what it returns, and when to use another tool instead.

EXAM TRAP
  Fixing a wrong tool choice with a routing layer or more examples first. Rewrite the descriptions first:
  it is the cheapest change and it targets the cause.

RUN
  python step1_tools.py          checks the definitions, no key needed
  python step1_tools.py --live   real Claude picks a tool for each test message
"""

from __future__ import annotations

from claude_env import LIVE, MODEL, get_client, reply, tool_use


def tool(name: str, description: str, **props: dict) -> dict:
    """One tool in MCP's format: name, description and a JSON Schema under inputSchema."""
    return {"name": name, "description": description,
            "inputSchema": {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}}


# Step 1: The vague version. Both tools "get expense information", so Claude has nothing to choose by.
VAGUE = {"get_expense": "Gets expense information.", "search_expenses": "Gets expense information for an employee."}

# Step 2: The clear version of the similar pair. Each states its purpose, its input format, what comes
# back, and the case where the OTHER tool is right.
SIMILAR = [
    tool("get_expense",
         "Get ONE expense claim when you already have its id. Input: expense_id, format EX-123. Returns amount, "
         "category, status and receipt. Do not use it to find claims by person or month: use search_expenses.",
         expense_id={"type": "string", "description": "Claim id, format EX-123"}),
    tool("search_expenses",
         "List an employee's expense claims for one month when you do NOT have an id. Input: employee_id (format "
         "EMP-12) and month (YYYY-MM). Returns ids and amounts only. For the details of one claim use get_expense.",
         employee_id={"type": "string", "description": "Employee id, format EMP-12"},
         month={"type": "string", "description": "Month as YYYY-MM"}),
]

# Step 3: The two tools that change something. Their limits are in the description so Claude can plan
# around them; step 4 of the exercise enforces the limit in code, because a description can't.
ACTIONS = [
    tool("approve_reimbursement",
         "Pay back one claim. Input: expense_id and the exact amount in dollars. Works up to $500; larger amounts "
         "must go to escalate_to_manager. Call get_expense first to confirm the amount.",
         expense_id={"type": "string"}, amount={"type": "number"}),
    tool("escalate_to_manager",
         "Hand a claim to a manager when it is over $500, breaks policy, or the employee asks for a person. "
         "Input: expense_id and a one-sentence reason. Returns a ticket id. It does not pay the claim.",
         expense_id={"type": "string"}, reason={"type": "string"}),
]
TOOLS = SIMILAR + ACTIONS


def for_claude(tools: list[dict]) -> list[dict]:
    """The Messages API calls the same schema input_schema. The Agent SDK does this step for MCP servers."""
    return [{"name": t["name"], "description": t["description"], "input_schema": t["inputSchema"]} for t in tools]


TESTS = [("What is the status of EX-204?", "get_expense"),
         ("What did EMP-12 claim in November 2026?", "search_expenses")]
SCRIPT = [reply("tool_use", tool_use("t1", "get_expense", {"expense_id": "EX-204"})),
          reply("tool_use", tool_use("t2", "search_expenses", {"employee_id": "EMP-12", "month": "2026-11"}))]


def check(name: str, ok: bool) -> None:
    print(("PASS " if ok else "FAIL ") + name)


def main() -> None:
    print("[1] vague pair:")
    for name, words in VAGUE.items():
        print(f"      {name}: {words}")
    print("[2] clear pair:")
    for t in SIMILAR:
        print(f"      {t['name']}: {t['description'][:62]}...")
    print("[3] action tools: " + ", ".join(t["name"] for t in ACTIONS))

    # Step 4: Send each test message with all four tools and look at which one comes back. Without --live
    # the replies are scripted, so only a --live run tells you how well your descriptions work.
    client = get_client(SCRIPT)
    picked = []
    for message, expected in TESTS:
        response = client.messages.create(model=MODEL, max_tokens=16000, tools=for_claude(TOOLS),
                                          messages=[{"role": "user", "content": message}])
        name = next((b.name for b in response.content if b.type == "tool_use"), "no tool")
        picked.append(name == expected)
        print(f"[4] {message}\n      {'Claude' if LIVE else 'scripted Claude'} picked {name}")

    a, b = SIMILAR
    check("4 tools, each with a different description", len({t["description"] for t in TOOLS}) == 4)
    check("the similar tools each name the other as the alternative", b["name"] in a["description"] and a["name"] in b["description"])
    check("every input is required and unknown inputs are refused",
          all(t["inputSchema"]["required"] and not t["inputSchema"]["additionalProperties"] for t in TOOLS))
    check("each test message reached the right tool", all(picked))


if __name__ == "__main__":
    main()
