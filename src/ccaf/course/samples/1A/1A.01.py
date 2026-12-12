"""1A.01 · Agents, Workflows, and Chatbots — What's Actually Different

Problem: A customer asks where order A-1001 is and when it will ship. A chatbot
makes one call with no tools, so it can't see the order and can only guess.

Solution: Handle the same question three ways. A workflow runs steps that code
fixed in advance. An agent is an augmented LLM: it picks tools in a loop until
the goal is met, which needs all four pillars (perception, selection, execution
and iteration).

Flow:
  Chatbot:  question -> one model call -> guessed reply
  Workflow: parse order id -> look up order -> check stock -> model writes reply
  Agent:    read goal + results -> pick a tool -> code runs it ↺

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json turns dicts into text for the model; re finds the order id.
import json
import re

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# One model and one client, shared by all three designs so only the design differs.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from the environment

# A tiny in-memory shop database. The workflow reads it directly in code; the
# agent can only reach it through the tools defined below.
ORDERS = {"A-1001": {"sku": "SKU-7", "status": "backordered"}}  # order id -> order
STOCK = {"SKU-7": {"on_hand": 0, "restock_date": "2026-10-14"}}  # SKU -> stock level


# A response holds a list of content blocks (text, tool_use, ...); keep only the text.
def text(response: anthropic.types.Message) -> str:
    return "".join(b.text for b in response.content if b.type == "text")


# ---------------------------------------------------------------- 1. chatbot
# CHATBOT (steps 1-3): one call, no tools. It can talk about orders but can't see one.
def chatbot(question: str) -> str:
    # Step 2: one model call with only the question. There are no tools, so
    # Claude can't look at the order.
    response = client.messages.create(
        model=MODEL, max_tokens=16000, messages=[{"role": "user", "content": question}]
    )
    return text(response)  # Step 3: whatever Claude says is a guess


# ---------------------------------------------------------------- 2. workflow
# WORKFLOW (steps 4-7): code decides every step. The LLM only writes the final reply.
def workflow(question: str) -> str:
    # Steps 4-6 are plain code: the same three lookups run every time, in this order.
    order_id = re.search(r"A-\d{4}", question).group()  # Step 4: parse order id (code)
    order = ORDERS[order_id]                             # Step 5: look up order (code)
    stock = STOCK[order["sku"]]                          # Step 6: check stock (code)
    # The code gathered the facts, so the model only has to phrase the answer.
    facts = json.dumps({"order": order, "stock": stock})
    prompt = f"Answer using only these facts: {facts}\n\nQuestion: {question}"
    # Step 7: one model call turns the facts into a reply for the customer.
    response = client.messages.create(
        model=MODEL, max_tokens=16000, messages=[{"role": "user", "content": prompt}]
    )
    return text(response)  # the reply, written only from the facts code found


# ---------------------------------------------------------------- 3. agent
# AGENT (steps 8-10): the model chooses which tools to call, in what order, and when to stop.

# tool() builds one tool definition: a name, the description Claude reads to decide
# when to use it, and a JSON schema for its single string input.
def tool(name: str, description: str, param: str) -> dict:
    return {
        "name": name,                # what Claude calls the tool
        "description": description,  # what Claude reads to decide when to use it
        "strict": True,  # Claude's input must match the schema exactly
        # The input: one required string parameter and nothing else.
        "input_schema": {
            "type": "object",
            "properties": {param: {"type": "string"}},  # one string field
            "required": [param],
            "additionalProperties": False,  # reject any extra keys
        },
    }


# The two tools the agent can choose between. It decides the order itself:
# get_order gives the SKU, which check_stock needs.
TOOLS = [
    tool("get_order", "Look up an order by id, e.g. A-1001.", "order_id"),  # id -> order + SKU
    tool("check_stock", "Check stock and restock date for a SKU.", "sku"),  # SKU -> stock
]


# Runs the tool Claude picked. A missing id comes back as an error result, not
# an exception, so Claude can read it and react.
def run_tool(name: str, args: dict) -> str:
    # Pick the table and the input key that belong to this tool.
    table, key = (ORDERS, "order_id") if name == "get_order" else (STOCK, "sku")
    # Tool results go back to Claude as text, so return the row as JSON.
    return json.dumps(table.get(args[key], {"error": "not found"}))


# The agent loop: Claude decides, code executes, the results go back, repeat.
def agent(question: str) -> str:
    # The conversation is the agent's memory: the goal, then every turn and result.
    messages = [{"role": "user", "content": question}]
    for _ in range(10):  # ITERATION: ↺ back to step 8 until done (bounded, see 1A.04)
        # Step 8 (PERCEPTION): Claude reads the goal plus every observation so far,
        # and sees which tools it may use.
        response = client.messages.create(
            model=MODEL, max_tokens=16000, tools=TOOLS, messages=messages
        )
        # Keep Claude's whole turn, including its tool_use blocks, in the history.
        messages.append({"role": "assistant", "content": response.content})
        # Claude stops asking for tools once it has everything it needs.
        if response.stop_reason != "tool_use":
            return text(response)  # no tool asked for: the goal is met

        # Step 9 (SELECTION) happened inside the model: each tool_use block names a
        # tool and its input. Step 10 (EXECUTION) happens here, in code.
        # One tool_result per tool_use; tool_use_id ties each result to its call.
        results = [
            {"type": "tool_result", "tool_use_id": b.id,  # which call this answers
             "content": run_tool(b.name, b.input)}
            for b in response.content if b.type == "tool_use"  # every call in this turn
        ]
        # The results go back as the next user turn, and the loop returns to step 8.
        messages.append({"role": "user", "content": results})
    # Safety net: stop after 10 turns even if Claude never finishes.
    return "Stopped: turn limit reached."


# Run all three designs on the same question when the file is run directly.
if __name__ == "__main__":
    question = "Where is my order A-1001 and when will it ship?"  # Step 1: the question
    # Same question, three designs: compare what each one can actually answer.
    for style in (chatbot, workflow, agent):
        print(f"--- {style.__name__}\n{style(question)}\n")
