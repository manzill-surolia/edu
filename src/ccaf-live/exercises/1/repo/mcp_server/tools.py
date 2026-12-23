"""
E1.1 · Four MCP tools, two of them easy to confuse
Domain 2 · Tool Design & MCP Integration (18%)

WHAT THE EXAM TESTS
  - Claude picks a tool by its description, so that is where a wrong
    choice gets fixed.
  - A good description gives the purpose, input formats, example
    queries, edge cases, what comes back, and when to use the other
    tool.
  - Two similar tools each name the other one: "for the status or
    receipt of a claim use get_expense".

KEY IDEAS
  - Rewriting two descriptions is the cheapest fix, and it removes the
    cause: with near-identical descriptions the choice is unreliable.
  - Distractor: "add a routing layer that picks the tool from keywords".
    Wrong as the first fix: it is more code to maintain, and it takes
    the choice away from Claude, which understands the message better
    than a keyword list.
  - Distractor: "add 5-8 few-shot examples of the right choice to the
    prompt". Wrong as the first fix: more tokens in every request, and
    the descriptions stay vague.
  - Distractor: "merge both into one lookup tool". Wrong as the first
    fix: it can work, but it takes far more effort than two better
    descriptions.

RUN
  python -m mcp_server.tools          scripted choices, no key needed
  python -m mcp_server.tools --live   real Claude picks
"""

from __future__ import annotations

from claude_env import MODEL


def tool(name: str, description: str, **props: dict) -> dict:
    """One tool in MCP's format: name, description and a JSON Schema under inputSchema."""
    return {"name": name, "description": description,
            "inputSchema": {"type": "object", "properties": props, "required": list(props),
                            "additionalProperties": False}}


# Step 1: The vague version, kept to compare with. Both tools "get expense information", so only their
# names and inputs hint at the difference, and Claude's choice is unreliable.
VAGUE = {"get_expense": "Gets expense information.", "search_expenses": "Gets expense information for an employee."}

# Step 2: The clear version of the similar pair. Each states its purpose, an example question, its input
# format, what comes back, the edge case, and when the OTHER tool is right.
SIMILAR = [
    tool("get_expense",
         "Get ONE expense claim when you already have its id, for example 'What is the status of EX-204?'. Input: "
         "expense_id, format EX-123. Returns amount, category, status and receipt. An unknown id is an error. "
         "Do not use it to find claims by person or month: use search_expenses.",
         expense_id={"type": "string", "description": "Claim id, format EX-123"}),
    tool("search_expenses",
         "List an employee's expense claims for one month when you do NOT have an id, for example 'What did I claim "
         "in November 2026?'. Input: employee_id (format EMP-12) and month (YYYY-MM). Returns the id, category and "
         "amount of each claim. An empty list means no claims that month. For the status or receipt of a claim use "
         "get_expense.",
         employee_id={"type": "string", "description": "Employee id, format EMP-12"},
         month={"type": "string", "description": "Month as YYYY-MM"}),
]

# Step 3: The two tools that change something. Their limits are in the description so Claude can plan
# around them; hooks/payment_limit.py enforces the $500 in code, because a description can't.
ACTIONS = [
    tool("approve_reimbursement",
         "Pay back one claim. Input: expense_id and the exact amount in dollars. Works up to $500; larger amounts "
         "must go to escalate_to_manager. Call get_expense first to confirm the amount.",
         expense_id={"type": "string"}, amount={"type": "number"}),
    tool("escalate_to_manager",
         "Hand a claim to a manager when it is over $500, when the policy doesn't cover the case, or at once when "
         "the employee asks for a person. Not for a missing receipt: explain the rule instead. Input: expense_id, a "
         "one-sentence reason and the action you recommend. Returns a ticket id. It does not pay the claim.",
         expense_id={"type": ["string", "null"],
                     "description": "The claim, or null if the employee just wants a person"},
         reason={"type": "string"}, recommended_action={"type": "string"}),
]
TOOLS = SIMILAR + ACTIONS


def for_claude(tools: list[dict]) -> list[dict]:
    """The same tools for the Messages API, which calls the schema input_schema. strict makes Claude's inputs
    match it. With an MCP server the Agent SDK and Claude Code do this translation for you."""
    return [{"name": t["name"], "description": t["description"], "input_schema": t["inputSchema"], "strict": True}
            for t in tools]


def pick_tool(client, message: str, tools: list[dict]) -> str:
    # Step 4: Send a test message with all four tools and look at which one comes back. Without --live the
    # reply is scripted, so only a --live run, which tries both versions, tells you how well they work.
    response = client.messages.create(model=MODEL, max_tokens=16000, tools=for_claude(tools),
                                      messages=[{"role": "user", "content": message}])
    return next((b.name for b in response.content if b.type == "tool_use"), "no tool")


def main() -> None:
    from claude_env import LIVE, get_client
    from demo import tool_choice
    from demo.checks import check
    from explain import explained

    say = explained({
        1: "Claude picks a tool by its description. These two say nearly the same, so the choice is unreliable.",
        2: "Now each one says what it is for, gives an example question, and names the other tool for what it doesn't cover.",
        3: "These two change something, so they state their limits. That helps Claude plan, but only code can enforce a limit.",
        4: "Now the test: Claude gets each message with all four tools. Only a --live run shows how well the descriptions work.",
    })
    say("[1] vague pair:")
    for name, words in VAGUE.items():
        print(f"      {name}: {words}")
    say("[2] clear pair:")
    for t in SIMILAR:
        print(f"      {t['name']}: {t['description'][:62]}...")
    say("[3] action tools: " + ", ".join(t["name"] for t in ACTIONS))

    vague = [{**t, "description": VAGUE.get(t["name"], t["description"])} for t in TOOLS]
    client, right = get_client(tool_choice.SCRIPT), []
    for message, expected in tool_choice.TESTS:
        say(f"[4] {message}")
        if LIVE:  # a scripted pick can't show what the vague version does
            print(f"      vague pair: Claude picked {pick_tool(client, message, vague)}")
        name = pick_tool(client, message, TOOLS)
        right.append(name == expected)
        print(f"      {'clear pair: Claude' if LIVE else 'scripted Claude'} picked {name}")

    print()
    a, b = SIMILAR
    check("4 tools, each with a different description", len({t["description"] for t in TOOLS}) == 4)
    check("the similar tools each name the other as the alternative",
          b["name"] in a["description"] and a["name"] in b["description"])
    check("every input is required and unknown inputs are refused",
          all(t["inputSchema"]["required"] and not t["inputSchema"]["additionalProperties"] for t in TOOLS))
    check("each test message reached the right tool", all(right))


if __name__ == "__main__":
    main()
