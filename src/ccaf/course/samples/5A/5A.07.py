"""5A.07 · Trim Strategies — Filter, Summarize, Reference

Problem: Tool results come in different shapes: a bloated order record, a long
deploy log, a 2,000-row stock table. No single way of shrinking them fits all
three: filtering only works on records, a summary loses the exact values a
table holds, and a trim that cuts something required (an error line, an order's
ETA) fails silently, with no record of what was dropped.

Solution: Three ways to shrink a tool result before it enters the conversation.
FILTER keeps an allowlist of fields from a record. SUMMARIZE has a model
condense free text. REFERENCE stores the full output and returns a handle, plus
a fetch_ref tool for exact slices later. choose_strategy() picks one from the
result's shape, its size and whether exact values matter. An over-trim guard
checks the required content survived and falls back to a reference if it
didn't, and a trim audit log records every decision.

Flow:
  Trim:     tool result -> choose a strategy -> filter, summarize or reference -> over-trim guard -> log to audit
  Fallback: required content lost -> store as a reference
  Later:    exact values needed -> fetch_ref returns a slice

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json sizes and builds results; re finds required lines in logs.
import json
import re

# The Anthropic SDK: the client used by the SUMMARIZE strategy.
import anthropic

# The model to call, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()

# The trim policy: a size threshold, the fields worth keeping per tool (FILTER),
# and what each tool's result must still contain after a trim.
KEEP_UNDER_CHARS = 1500  # results this small go through untouched
ALLOWLIST = {"get_order": ["order_id", "status", "eta", "total", "currency"]}
REQUIRED = {  # OVER-TRIM GUARD: what each tool's trimmed result must still contain
    "get_order": ["status", "eta"],  # these fields' values
    "deploy_log": [r"ERROR .*"],  # every error line, verbatim
}
REFS: dict[str, object] = {}  # reference store: handle -> full output
AUDIT: list[dict] = []  # TRIM AUDIT LOG: one entry per decision


# Step 2: pick a strategy from the result's size, its shape and whether exact values matter.
def choose_strategy(tool: str, output, needs_exact: bool) -> str:
    size = len(json.dumps(output))  # its size as text in the conversation
    if size <= KEEP_UNDER_CHARS:
        return "keep"  # small enough: trimming would save little
    if isinstance(output, dict) and tool in ALLOWLIST:
        return "filter"  # structured, and we know which fields matter
    if isinstance(output, list) or needs_exact:
        return "reference"  # tables, or values someone may need exactly later
    return "summarize"  # long prose or logs, where the gist is enough


# FILTER: keep only the allowlisted fields of a record.
def filter_fields(tool: str, output: dict) -> str:
    return json.dumps({k: output[k] for k in ALLOWLIST[tool] if k in output})


# SUMMARIZE: a model condenses free text, told to keep the error lines verbatim.
def summarize(output: str) -> str:
    response = client.messages.create(  # one quick, low-effort call
        model=MODEL, max_tokens=4000, output_config={"effort": "low"},
        system="Condense this log for an engineer in under 120 words. Copy every "
               "line that contains ERROR exactly as written.",  # what the guard checks
        messages=[{"role": "user", "content": output}])
    if response.stop_reason != "end_turn":  # a cut-off summary could drop error lines
        raise RuntimeError(f"stopped early: {response.stop_reason}")
    return "".join(b.text for b in response.content if b.type == "text")


# REFERENCE: store the full output; return a handle, its size and a short preview.
def reference(tool: str, output) -> str:
    handle = f"ref://{tool}/{len(REFS) + 1}"  # a unique handle per stored output
    REFS[handle] = output  # the full output stays outside the conversation
    unit = "rows" if isinstance(output, list) else "chars"
    preview = output[:3] if isinstance(output, list) else output[:160]  # a small taste
    # What Claude sees: the handle, the size, a preview, and how to get exact values.
    return json.dumps({"ref": handle, unit: len(output), "preview": preview,
                       "note": f"Call fetch_ref(ref, start, stop) for exact {unit}."})


# Step 9: return a slice of the stored output behind a handle, exactly as stored.
def fetch_ref(ref: str, start: int, stop: int) -> str:
    """The tool Claude calls when it needs the exact values behind a handle."""
    return json.dumps(REFS[ref][start:stop])


# Step 4: the OVER-TRIM GUARD. True only if everything REQUIRED for this tool survived.
def guard_ok(tool: str, original, trimmed: str) -> bool:
    for pattern in REQUIRED.get(tool, []):
        # Text: every regex match must appear. A record: the field's value must appear.
        needed = re.findall(pattern, original) if isinstance(original, str) \
            else [str(original.get(pattern, ""))]
        if any(n not in trimmed for n in needed):  # something required was lost
            return False
    return True


# Step 1: every tool result passes through trim() before it enters the conversation.
def trim(tool: str, output, needs_exact: bool = False) -> str:
    strategy = choose_strategy(tool, output, needs_exact)  # Step 2
    before = json.dumps(output) if not isinstance(output, str) else output  # as text
    # Step 3: run the chosen strategy (the lambdas make sure only that one runs).
    result = {"keep": lambda: before,  # unchanged
              "filter": lambda: filter_fields(tool, output),
              "summarize": lambda: summarize(output),
              "reference": lambda: reference(tool, output)}[strategy]()
    # Step 4: check that the trim kept what it must.
    if strategy != "keep" and not guard_ok(tool, output, result):
        # Step 6: required content was lost, so log the over-trim...
        AUDIT.append({"tool": tool, "strategy": strategy, "event": "over-trimmed"})
        strategy, result = "reference", reference(tool, output)  # Step 7: lose nothing
    # For a filter, note which fields were dropped (the audit shows the first five).
    dropped = sorted(set(output) - set(json.loads(result))) \
        if strategy == "filter" else []
    # Step 5: record the decision, with the size before and after.
    AUDIT.append({"tool": tool, "strategy": strategy, "chars_before": len(before),
                  "chars_after": len(result), "dropped": dropped[:5]})
    return result


# Three results of different shapes, each trimmed by the strategy that suits it.
if __name__ == "__main__":
    # A bloated order record: five useful fields and 40 audit entries.
    order = {"order_id": "A-1001", "status": "shipped", "eta": "2026-10-06",
             "total": 361.0, "currency": "EUR",
             **{f"audit_{i}": {"actor": f"svc-{i}", "ok": True} for i in range(40)}}
    # A 60-line deploy log with two ERROR lines that must survive.
    log = "\n".join(
        f"2026-10-02T09:{m:02d}:00 INFO step {m} ok" if m not in (17, 41)
        else f"2026-10-02T09:{m:02d}:00 ERROR migration {m} failed: lock timeout"
        for m in range(60))  # minutes 17 and 41 fail
    # A 2,000-row stock table, where exact values may be needed later.
    stock = [{"sku": f"SKU-{i:04d}", "bin": f"B{i % 40}", "qty": (i * 7) % 23}
             for i in range(2000)]

    # Step 1: each result goes through trim(); the strategy follows its shape.
    print("get_order  ->", trim("get_order", order))  # FILTER
    print("deploy_log ->", trim("deploy_log", log))  # SUMMARIZE, checked by the guard
    handle = json.loads(trim("stock_dump", stock, needs_exact=True))["ref"]  # REFERENCE
    print(f"stock_dump -> {handle} (2,000 rows stay outside the context)")
    # Step 8: exact values are needed later, so fetch two rows by their handle.
    print("fetch_ref  ->", fetch_ref(handle, 1500, 1502))

    # The audit log: every trim decision, including any over-trim fallback.
    print("\nTrim audit log:")
    for entry in AUDIT:
        print("  " + json.dumps(entry))
