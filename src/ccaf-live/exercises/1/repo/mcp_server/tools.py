"""Four MCP tools for expense claims, two of them easy to confuse.

Each description says what the tool is for and when to use the other.
  - Two tools look up claims, two change something.
  - A test sends sample messages and checks which tool Claude picks.

Run:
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


# Step 1: See the selection confusion of two tools with similar functionality and one-line descriptions.
#
#   Picture two look-up tools, get_expense and search_expenses, labelled "Gets expense information." and "Gets expense information for an employee." When an employee asks "What is the status of EX-204?", Claude has only the names and inputs to tell them apart, so it may pick the wrong one.
#
#   Good practice: Give each tool a description that says how it differs from similar tools, because Claude chooses between tools mainly by reading their descriptions.
#   Bad practice: Describing two look-up tools both as "Gets expense information" (VAGUE here): Claude has to guess, and picks the wrong one for some questions.
#
#   So we keep that vague pair as the "before", to compare with the clear one in Step 2; a --live run of main() sends each test message with both versions to pick_tool(client, message, tools).
# VAGUE maps each look-up tool's name to its one-line description; main() swaps these into a copy of TOOLS for the comparison.
VAGUE = {"get_expense": "Gets expense information.", "search_expenses": "Gets expense information for an employee."}

# Step 2: Write detailed descriptions that clearly differentiate each tool's purpose, expected inputs, and boundary conditions.
#
#   Claude chooses a tool by reading its description, like a new colleague reading the labels on two drawers. A good label says what is inside, gives an example question, names the input it needs (EX-123) and says when to open the other drawer instead.
#
#   Good practice: Write each tool description with its purpose, an example question, the input format, what it returns, its edge cases and which tool to use instead.
#   Bad practice: A one-line description that only restates the tool's name: Claude can't tell when to use it or what input it expects.
#
#   So each look-up tool states its purpose, an example, its input format, what comes back, its edge case, and the other tool for what it doesn't cover: tool(name, description, **props) builds each one.
SIMILAR = [
    # tool("get_expense", ...) is for ONE claim whose id you already have; an unknown id is an error, and questions by person or month go to search_expenses.
    tool("get_expense",
         "Get ONE expense claim when you already have its id, for example 'What is the status of EX-204?'. Input: "
         "expense_id, format EX-123. Returns amount, category, status and receipt. An unknown id is an error. "
         "Do not use it to find claims by person or month: use search_expenses.",
         expense_id={"type": "string", "description": "Claim id, format EX-123"}),
    # tool("search_expenses", ...) lists one month's claims when there is no id; an empty list means none, and status or receipt questions go to get_expense.
    tool("search_expenses",
         "List an employee's expense claims for one month when you do NOT have an id, for example 'What did I claim "
         "in November 2026?'. Input: employee_id (format EMP-12) and month (YYYY-MM). Returns the id, category and "
         "amount of each claim. An empty list means no claims that month. For the status or receipt of a claim use "
         "get_expense.",
         employee_id={"type": "string", "description": "Employee id, format EMP-12"},
         month={"type": "string", "description": "Month as YYYY-MM"}),
]

# Step 3: State the boundary conditions of the two tools that change something: the $500 limit, and when to hand over.
#
#   approve_reimbursement and escalate_to_manager don't just read: one pays money, the other opens a ticket for a manager. If Claude knows that payments stop at $500 and that a missing receipt is no reason for a manager, it can pick the right one before it acts.
#
#   Good practice: State the limits of tools that change things, such as an amount or when to hand over, in their descriptions, and enforce the same limits in code.
#   Bad practice: Leaving an action tool's limits unstated: Claude learns of the $500 limit only from a blocked payment, so it escalates late or tries again.
#
#   So each description says its limit and its alternative, but a description is only advice: hooks/payment_limit.py enforces the limit in code. tool(name, description, **props) builds both tools.
ACTIONS = [
    # tool("approve_reimbursement", ...) pays up to $500, sends larger amounts to escalate_to_manager, and asks for get_expense first to confirm the amount.
    tool("approve_reimbursement",
         "Pay back one claim. Input: expense_id and the exact amount in dollars. Works up to $500; larger amounts "
         "must go to escalate_to_manager. Call get_expense first to confirm the amount.",
         expense_id={"type": "string"}, amount={"type": "number"}),
    # tool("escalate_to_manager", ...) says when to hand over and when not (a missing receipt), and that it returns a ticket id but pays nothing.
    tool("escalate_to_manager",
         "Hand a claim to a manager when it is over $500, when the policy doesn't cover the case, or at once when "
         "the employee asks for a person. Not for a missing receipt: explain the rule instead. Input: expense_id, a "
         "one-sentence reason and the action you recommend. Returns a ticket id. It does not pay the claim.",
         expense_id={"type": ["string", "null"],
                     "description": "The claim, or null if the employee just wants a person"},
         reason={"type": "string"}, recommended_action={"type": "string"}),
]
# TOOLS = SIMILAR + ACTIONS is the one set of four: agent/loop.py gives it to Claude, mcp_server/server.py serves it.
TOOLS = SIMILAR + ACTIONS


def for_claude(tools: list[dict]) -> list[dict]:
    """The same tools for the Messages API, which calls the schema input_schema.

    strict makes Claude's inputs match it.
    With an MCP server, the Agent SDK and Claude Code translate for you.
    """
    return [{"name": t["name"], "description": t["description"], "input_schema": t["inputSchema"], "strict": True}
            for t in tools]


def pick_tool(client, message: str, tools: list[dict]) -> str:
    # Step 4: Check that the descriptions avoid selection confusion: send a test message with all four tools.
    #
    #   A description can read well to us and still mislead Claude. The only proof is to ask: give Claude "What did EMP-12 claim in November 2026?" with all four tools, and see whether it calls search_expenses or get_expense.
    #
    #   Good practice: Test tool descriptions by sending Claude sample questions with all the tools and checking which tool it calls, before you rely on them.
    #   Bad practice: Judging descriptions only by reading them yourself: wording that looks clear to you can still send Claude to the wrong tool.
    #
    #   So the test sends each sample message with the tools and reads which tool Claude asked for; without --live the reply is scripted: pick_tool(client, message, tools) does it.
    # client.messages.create(...) sends the message with the tools in the Messages API's form, for_claude(tools), so Claude can pick one.
    response = client.messages.create(model=MODEL, max_tokens=16000, tools=for_claude(tools),
                                      messages=[{"role": "user", "content": message}])
    # The name of the first tool_use block in response.content is Claude's pick, or "no tool" if Claude answered in text.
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
