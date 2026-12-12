"""2A.09 · Selection Heuristics and Tool-Selection Failures

Problem: Tool selection fails in two ways. An overlap: get_order and
track_shipment both claim "delivery status", so "where is my order" has two good
matches and the pick can change from run to run. A gap: no tool handles an
address change, so that request has no good match at all. Without a record of
each decision, neither failure shows up.

Solution: A palette with a deliberate overlap and a gap is fixed with
disambiguation clauses plus a fallback tool. Each query is routed twice against
the palette before and after the fix and classed as picked, no tool or
ambiguous, and every decision goes to a JSON-lines routing log.

Flow:
  Palettes:   before, with overlap and gap -> after, with clauses and fallback
  Each query: route twice per palette -> log every decision -> classify the picks ↺
  Report:     before vs after table -> first line of the log

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json writes log lines, tempfile finds a temp folder for the
# log, and datetime stamps each decision.
import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path  # the log file's path

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model to call, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()
LOG = Path(tempfile.gettempdir()) / "routing-2A.09.jsonl"  # the JSON-lines routing log
RUNS = 2  # route each query twice: picks that differ reveal an ambiguity


# Builds one strict tool definition with a single string input.
def tool(name: str, description: str, param: str) -> dict:
    return {
        "name": name, "description": description, "strict": True,
        # The input: one required string parameter and nothing else.
        "input_schema": {
            "type": "object",
            "properties": {param: {"type": "string"}},  # the one input
            "required": [param],
            "additionalProperties": False,  # reject any extra keys
        },
    }


# A tool both palettes share; it overlaps with nothing.
STOCK = tool("check_stock", "Units on hand and restock date for a SKU, e.g. SKU-7.",
             "sku")
# Step 1 (BEFORE): TWO GOOD MATCHES for "where is my order", NO GOOD MATCH for addresses.
BEFORE = [
    tool("get_order", "Look up an order and its delivery status.", "order_id"),  # overlap
    tool("track_shipment", "Track a delivery and its status.", "order_id"),      # overlap
    STOCK,
]
# Step 2 (AFTER): DISAMBIGUATION: each says where its job ends and which tool takes
# over. A FALLBACK tool fills the gap.
AFTER = [
    tool("get_order", "Order contents, payment and order status (placed, shipped, "
         "delivered). For where a shipped parcel is now or when it will arrive, "
         "use track_shipment instead.", "order_id"),  # hands off to track_shipment
    tool("track_shipment", "Carrier, latest scan and arrival date for an order "
         "that has shipped. Use it for 'where is my order/parcel' and 'when will it "
         "arrive'. For contents or whether it has shipped, use get_order.",
         "order_id"),  # hands back to get_order
    STOCK,
    tool("hand_off_to_human", "Pass the request to a person. Use it when the "
         "customer needs a change that no other tool can make, such as a new "
         "delivery address or a cancellation.", "summary"),  # FALLBACK for the gap
]
# Three test queries: one clear, one that hits the overlap, one that hits the gap.
QUERIES = [  # (query, the tool that should handle it)
    ("Is SKU-7 in stock?", "check_stock"),  # clear: one good match
    ("Where is my order A-1002?", "track_shipment"),  # the overlap
    ("Please change the delivery address on A-1002 to 5 Elm St.",
     "hand_off_to_human"),  # the gap
]


# One routing decision: which tool Claude picks for the query, written to the
# log. The tool is never run; only the choice matters here.
def decide(query: str, palette: list[dict], label: str, run: int) -> dict:
    # Step 3: route the query against this palette.
    response = client.messages.create(
        model=MODEL, max_tokens=16000, output_config={"effort": "low"},
        system="You are the support assistant for a small online shop.",
        tools=palette, messages=[{"role": "user", "content": query}],  # before or after
    )
    stopped = response.stop_reason in ("max_tokens", "refusal")  # don't trust it
    # The first tool_use block is the pick; a stopped turn counts as no pick.
    call = None if stopped else next(
        (b for b in response.content if b.type == "tool_use"), None)
    text = "".join(b.text for b in response.content if b.type == "text")  # any reply text
    # Everything worth knowing about this decision, as one log record.
    decision = {
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),  # when, in UTC
        "palette": label, "run": run, "query": query,  # which palette, run and query
        "stop_reason": response.stop_reason,
        "tool": call.name if call else None,  # the pick, or None
        "input": call.input if call else None,
        "asked": call is None and "?" in text,  # a reply that asks which one
    }
    with LOG.open("a", encoding="utf-8") as f:  # Step 4: PRODUCTION LOG, one line each
        f.write(json.dumps(decision) + "\n")
    return decision


# Step 5: classes one query's decisions. Different picks across runs are
# ambiguous; no pick is "no tool", or "ambiguous: asked" if Claude asked which.
def classify(decisions: list[dict]) -> str:
    picks = {d["tool"] for d in decisions}  # the distinct picks across the runs
    if len(picks) > 1:
        return "ambiguous: " + " / ".join(sorted(str(p) for p in picks))  # runs disagree
    pick = decisions[0]["tool"]  # every run picked the same
    if pick is None:
        return "ambiguous: asked" if any(d["asked"] for d in decisions) else "no tool"
    return f"picked {pick}"


# Route every query against both palettes and print a before/after table.
if __name__ == "__main__":
    LOG.unlink(missing_ok=True)  # start with an empty log
    print(f"{'query':58} {'before':30} after")
    for query, right in QUERIES:
        row = []  # the class for "before", then for "after"
        for label, palette in (("before", BEFORE), ("after", AFTER)):
            # Steps 3-5: route RUNS times, log each decision, then class them.
            decisions = [decide(query, palette, label, n) for n in range(RUNS)]
            row.append(classify(decisions))
        print(f"{query:58} {row[0]:30} {row[1]}   (want {right})")  # Step 6: before vs after
    # Step 7: the log holds every decision; show the first one.
    lines = LOG.read_text(encoding="utf-8").splitlines()
    print(f"\n{len(lines)} decisions logged to {LOG}; the first one:\n  {lines[0]}")
