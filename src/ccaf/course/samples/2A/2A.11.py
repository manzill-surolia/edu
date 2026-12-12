"""2A.11 · Tool Search for Large Catalogs

Problem: The shop has a 40-tool catalog. Sending every definition on every
request fills Claude's context with tools it won't use on this request and costs
input tokens each turn.

Solution: A 40-tool shop catalog where only two core tools load up front. The
rest are sent with defer_loading, so their definitions stay out of Claude's
context until the BM25 tool search tool finds them. One request shows what
Claude searched for, which tools the search loaded, and which tools Claude then
called.

Flow:
  Setup:     40-tool catalog -> 2 core tools load up front -> 38 deferred behind search
  Each turn: Claude searches -> search loads matches -> code runs the calls -> results back ↺
  Done:      no tool call -> return Claude's answer

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json encodes tool results and prints tool inputs.
import json

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model to call, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()

# Step 1: the catalog, as (name, parameter, description). The area prefix groups
# tools, so one search such as "loyalty points" matches the whole group.
CATALOG = [
    ("orders_get", "order_id", "Look up one order: items, total and status."),  # orders (core)
    ("orders_list", "customer_email", "List a customer's orders, newest first."),
    ("orders_cancel", "order_id", "Cancel an order that has not shipped yet."),
    ("orders_change_address", "order_id", "Change an unshipped order's address."),
    ("refunds_create", "order_id", "Refund an order in full."),  # refunds
    ("refunds_status", "order_id", "Status of a refund already requested."),
    ("refunds_policy", "category", "Return and refund rules for a category."),
    ("refunds_list", "customer_email", "Every refund paid to a customer."),
    ("stock_check", "sku", "Units on hand for a product SKU."),  # stock
    ("stock_restock_date", "sku", "Next restock date for a SKU."),
    ("stock_reserve", "sku", "Hold one unit of a SKU for a customer."),
    ("stock_warehouses", "sku", "Which warehouses hold a SKU."),
    ("shipping_track", "order_id", "Carrier, last scan and arrival date."),  # shipping
    ("shipping_rates", "postcode", "Delivery options and prices to a postcode."),
    ("shipping_return_label", "order_id", "Create a return label for an order."),
    ("shipping_report_lost", "order_id", "Open a lost-parcel claim."),
    ("loyalty_balance", "customer_email", "Loyalty points balance and tier."),  # loyalty (demo)
    ("loyalty_history", "customer_email", "Points earned and spent, per order."),
    ("loyalty_add_points", "order_id", "Credit loyalty points missing for an order."),
    ("loyalty_redeem", "customer_email", "Turn loyalty points into a discount code."),
    ("invoices_get", "order_id", "Link to the invoice PDF for an order."),  # invoices
    ("invoices_resend", "order_id", "Email an order's invoice again."),
    ("invoices_vat", "order_id", "VAT breakdown for an order."),
    ("invoices_correct", "order_id", "Fix the billing name or address."),
    ("customers_find", "customer_email", "Find a customer account by email."),  # customers (core)
    ("customers_preferences", "customer_email", "Marketing email preferences."),
    ("customers_delete", "customer_email", "Delete an account and its data."),
    ("customers_verify", "customer_email", "Send an identity check email."),
    ("reviews_list", "sku", "Customer reviews for a product."),  # reviews
    ("reviews_rating", "sku", "Average star rating for a product."),
    ("reviews_report", "sku", "Flag a review for moderation."),
    ("reviews_invite", "order_id", "Ask a customer to review an order."),
    ("promotions_check", "code", "Check whether a discount code is valid."),  # promotions
    ("promotions_active", "category", "Promotions running in a category."),
    ("promotions_create", "customer_email", "Make a one-off apology code."),
    ("promotions_expire", "code", "End a discount code early."),
    ("suppliers_lead_time", "sku", "Supplier lead time for a SKU."),  # suppliers
    ("suppliers_contact", "sku", "Supplier contact for a SKU."),
    ("suppliers_order", "sku", "Raise a purchase order with the supplier."),
    ("suppliers_defect", "sku", "Report a batch defect to the supplier."),
]  # 10 areas x 4 tools
# An example value for each kind of parameter, used as its description.
PARAM_DOCS = {"order_id": "e.g. A-1002", "customer_email": "e.g. jo@example.com",
              "sku": "e.g. SKU-7", "category": "e.g. kitchen",
              "postcode": "e.g. N1 9GU", "code": "e.g. AUTUMN10"}
CORE = {"orders_get", "customers_find"}  # used on most requests: never deferred
PARAM_OF = {name: param for name, param, _ in CATALOG}  # tool name -> its one parameter


# Builds one tool from a catalog row: a core tool loads up front, every other
# tool is deferred until a search finds it.
def make_tool(name: str, param: str, description: str) -> dict:
    t = {"name": name, "description": description, "input_schema": {
        "type": "object",  # one required string input
        "properties": {param: {"type": "string", "description": PARAM_DOCS[param]}},
        "required": [param],
        "additionalProperties": False,  # nothing else
    }}
    # A request allows at most 20 strict tools, so strict stays on the core tools;
    # run_tool() checks the inputs of the deferred ones.
    # Steps 2-3: core tools are strict and load up front; the rest get defer_loading.
    return t | ({"strict": True} if name in CORE else {"defer_loading": True})


# The search tool itself is never deferred.
SEARCH = {"type": "tool_search_tool_bm25_20251119", "name": "tool_search_tool_bm25"}
TOOLS = [SEARCH, *(make_tool(*row) for row in CATALOG)]  # the search tool + all 40
# The system prompt names the areas, so Claude knows what it can search for.
SYSTEM = ("You are the shop's support agent. Search for tools covering orders, "
          "refunds, stock, shipping, loyalty, invoices, customers, reviews, "
          "promotions and suppliers.")
# Stand-in loyalty data for the demo customer.
LOYALTY = {"jo@example.com": {"points": 1240, "tier": "silver"}}


# Runs one of our tools. Deferred tools aren't strict, so the input is checked here.
def run_tool(name: str, args: dict) -> tuple[str, bool]:
    value = args.get(PARAM_OF.get(name, ""))  # the tool's one parameter
    if not isinstance(value, str):
        return f"{name} needs a string {PARAM_OF.get(name)}; got {args}", True  # is_error
    # Fake results: the demo customer's balance, points added, or a stub for the rest.
    if name == "loyalty_balance" and value in LOYALTY:
        return json.dumps(LOYALTY[value]), False
    if name == "loyalty_add_points":  # credits the missing points
        return json.dumps({"order_id": value, "points_added": 25}), False
    return json.dumps({"tool": name, "input": value, "result": "ok (demo)"}), False


# The agent loop. The search runs on Anthropic's side inside a turn; only calls
# to our own tools come back for this code to run.
def agent(request: str, max_turns: int = 8) -> str:
    messages = [{"role": "user", "content": request}]  # the history starts with the request
    for _ in range(max_turns):  # bounded, so it can't run forever
        # Claude sees the core tools and the search tool; deferred ones once found.
        response = client.messages.create(model=MODEL, max_tokens=16000,
                                          system=SYSTEM, tools=TOOLS, messages=messages)
        messages.append({"role": "assistant", "content": response.content})  # keep its turn
        print(f"  ({response.usage.input_tokens} input tokens)")  # the cost of this turn
        # Show what happened on the server: the searches and the tools they loaded.
        for block in response.content:
            if block.type == "server_tool_use":  # Step 4: the search runs on Anthropic's side
                print(f"  search   {block.input.get('query')!r}")
            elif block.type == "tool_search_tool_result":
                # Step 5: the tools the search found are now loaded for Claude.
                if block.content.type == "tool_search_tool_search_result":
                    names = [ref.tool_name for ref in block.content.tool_references]
                    print(f"  loaded   {names}")
                else:  # tool_search_tool_result_error: an error block, not an exception
                    print(f"  search failed: {block.content.error_code}")
        if response.stop_reason == "pause_turn":
            continue  # send the paused turn back unchanged; the server resumes it
        if response.stop_reason in ("max_tokens", "refusal"):
            raise RuntimeError(f"stopped early: {response.stop_reason}")
        # Step 8: no call to one of our tools means Claude has its answer.
        if response.stop_reason != "tool_use":
            return "".join(b.text for b in response.content if b.type == "text")  # Step 9
        # One result per call to one of our tools.
        results = []
        for block in response.content:
            if block.type == "tool_use":  # our tools only: never answer srvtoolu_ ids
                output, failed = run_tool(block.name, block.input)  # Step 6: run it
                print(f"  call     {block.name}({json.dumps(block.input)}) -> {output}")
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": output, "is_error": failed})
        messages.append({"role": "user", "content": results})  # Step 7: ↺ step 4
    raise RuntimeError(f"no answer after {max_turns} turns")


# One request that needs deferred loyalty tools: watch the search find them.
if __name__ == "__main__":
    print(f"{len(CATALOG)} tools: {len(CORE)} loaded up front, "
          f"{len(CATALOG) - len(CORE)} deferred behind {SEARCH['name']}")
    # Answering needs loyalty_balance and loyalty_add_points, both deferred.
    print(agent("Hi, jo@example.com here. I didn't get loyalty points for order "
                "A-1002. What's my balance, and can you add the missing points?"))
