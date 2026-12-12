"""5A.06 · The Tool-Output Bloat Problem

Problem: An order API returns about 45 fields, most of them audit trails and
internal metadata, and Claude needs eight. Passed through raw, every get_order
result fills the conversation with noise, and because every later request in
the agent loop resends all earlier results, the waste grows with each lookup.

Solution: Trim in the tool wrapper, before the result enters the conversation:
keep the eight essential fields and shrink each item to its name and quantity.
That saves tokens once per result, and since every later request in the loop
resends those results, the saving compounds. The same three-lookup task runs
with raw and with trimmed tool output, and the token counts are compared.

Flow:
  Measure:    fetch one raw order -> count tokens raw and trimmed
  Agent loop: call Claude, count tokens -> backend returns 45 fields -> trim or pass raw -> result joins history ↺
  Compare:    same task, raw then trimmed -> print requests, tokens and cost

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json turns tool results into text for Claude.
import json

# The Anthropic SDK: the client that counts tokens and sends messages.
import anthropic

# The model to call, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()

PRICE_IN, PRICE_OUT = 4.00, 20.00  # USD per million tokens, claude-opus-5-5
# The eight fields the task actually needs; everything else is noise.
ESSENTIAL = ("order_id", "status", "placed_at", "eta", "carrier", "total",
             "currency", "items")


# A fake order backend that answers the way real ones often do: about 45 fields, of
# which only a handful matter for the task.
def order_api(order_id: str) -> dict:
    """A stand-in for a real backend: a few useful fields, buried in noise."""
    n = int(order_id[-1])  # vary the data by the order id's last digit
    return {
        # The useful fields.
        "order_id": order_id, "status": ["packed", "shipped", "delayed"][n % 3],
        "placed_at": f"2026-09-2{n}", "eta": f"2026-10-0{n + 2}",
        "carrier": "DPD", "total": 120.0 * n, "currency": "EUR",
        # Three items, each with warehouse details the task doesn't need.
        "items": [{"sku": f"SKU-{n}{i}", "name": f"Panel {i}", "qty": i,
                   "warehouse_bin": f"B{i}-{n}", "barcode": f"40012{n}{i:05d}",
                   "dims_mm": [600, 400, 18], "supplier_ref": f"SUP-{i:04d}"}
                  for i in range(1, 4)],  # items 1-3
        # NOISE: an audit trail, internal flags, marketing data and warehouse metadata.
        "audit_trail": [{"ts": f"2026-09-2{n}T0{h}:00:00Z", "actor": f"svc-{h}",
                         "event": "status_check", "ok": True} for h in range(10)],
        **{f"internal_flag_{k}": k % 2 == 0 for k in range(20)},  # 20 internal flags
        **{f"marketing_attr_{k}": f"segment-{k}" for k in range(15)},  # 15 attributes
        "warehouse_meta": {"site": "LDS-2", "shift": "B", "picker": "p-0912",
                           "pick_path": [f"A{i}" for i in range(25)]},
    }


# Step 5: the trim, done in the wrapper so the noise never enters the conversation.
def trimmed(raw: dict) -> dict:
    """TRIM AT THE WRAPPER: keep what the task needs, in a shape Claude can read."""
    out = {k: raw[k] for k in ESSENTIAL}  # the eight essential fields only
    out["items"] = [{"name": i["name"], "qty": i["qty"]} for i in raw["items"]]  # slim
    return out


# The one tool Claude can call. Its description lists only what the task needs.
TOOLS = [{
    "name": "get_order",
    "description": "Look up one order by id (format A-1234). Returns its status, "
                   "dates, carrier, total and items.",  # what Claude reads to choose it
    "strict": True,  # Claude's input must match the schema exactly
    "input_schema": {"type": "object",
                     "properties": {"order_id": {"type": "string"}},  # one string input
                     "required": ["order_id"], "additionalProperties": False},
}]


# The token count of one payload on its own, measured by the API with no generation.
def count(payload: dict) -> int:
    return client.messages.count_tokens(model=MODEL, messages=[
        {"role": "user", "content": json.dumps(payload)}]).input_tokens


# The agent loop for one task. wrap decides what a raw result looks like by the time
# it reaches Claude. Returns (requests, input tokens, output tokens).
def run(task: str, wrap) -> tuple[int, int, int]:
    messages = [{"role": "user", "content": task}]
    requests = total_in = total_out = 0  # running totals across the loop
    for _ in range(8):  # at most 8 requests
        # Step 3: call Claude, then add this request's tokens to the totals.
        response = client.messages.create(model=MODEL, max_tokens=8000, tools=TOOLS,
                                          output_config={"effort": "low"},
                                          messages=messages)
        requests += 1  # one more request sent
        total_in += response.usage.input_tokens  # each request resends every result
        total_out += response.usage.output_tokens
        messages.append({"role": "assistant", "content": response.content})  # history
        # No tool asked for: print the start of the answer and return the totals.
        if response.stop_reason != "tool_use":
            print("  " + "".join(b.text for b in response.content
                                 if b.type == "text")[:200])
            return requests, total_in, total_out  # the totals for the comparison table
        # Steps 4-6: fetch each order Claude asked for, wrap the result (trimmed or
        # raw), and add it to the history, where every later request resends it.
        messages.append({"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": b.id,
             "content": json.dumps(wrap(order_api(b.input["order_id"])))}  # Steps 4-5
            for b in response.content if b.type == "tool_use"]})  # Step 6
    raise RuntimeError("no answer after 8 requests")  # safety net


# Measure one result, then run the same task raw and trimmed, and compare.
if __name__ == "__main__":
    raw = order_api("A-1001")  # Step 1: one raw get_order result
    # Step 2: what the same result costs in tokens, raw and trimmed.
    print(f"one get_order result: {len(raw)} fields, {count(raw):,} tokens raw, "
          f"{count(trimmed(raw)):,} tokens trimmed\n")
    # The task needs three lookups, so three results pile up in the history.
    task = ("Look up orders A-1001, A-1002 and A-1003 one at a time, then tell me "
            "which arrives last and whether any is delayed.")
    rows = {}  # label -> (requests, input tokens, output tokens)
    # Step 7: the same task twice, with raw results and with trimmed ones.
    for label, wrap in (("raw tool output", lambda r: r),
                        ("trimmed at wrapper", trimmed)):
        print(label)
        rows[label] = run(task, wrap)  # Steps 3-6
    # Step 8: compare requests, input and output tokens, and cost.
    print(f"\n{'':<20}{'requests':>9}{'input tokens':>14}{'output':>8}{'cost $':>9}")
    for label, (n, tin, tout) in rows.items():
        print(f"{label:<20}{n:>9}{tin:>14,}{tout:>8,}"
              f"{(tin * PRICE_IN + tout * PRICE_OUT) / 1e6:>9.4f}")  # cost in USD
