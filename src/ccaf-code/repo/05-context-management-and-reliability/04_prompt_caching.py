"""
Lays out a request for prompt caching and models what it saves.

  - The cache is an exact prefix match: tools, system, then messages.
  - The breakpoint ends the stable part; volatile content goes after.
  - --live shows a cache write, then a cache read, in usage.

Run:
  python 04_prompt_caching.py          offline: layout check and cost model
  python 04_prompt_caching.py --live   two calls, prints cache write then
                                       cache read
"""

from __future__ import annotations

import json
import os
import sys

MODEL = os.environ.get("CLAUDE_MODEL", "claude-opus-5-6")

# Illustrative multipliers on the base input price (see header).
WRITE_5M, WRITE_1H, READ = 1.25, 2.0, 0.10
MIN_CACHEABLE_TOKENS = 512

# ---------------------------------------------------------------------------
# The stable prefix: a long reference document that every request shares, such
# as a product manual or a contract. In a real app this is loaded once at start-up
# and never edited per request. Freezing it is what makes the cache hit.
# ---------------------------------------------------------------------------
MANUAL = "\n".join(
    f"Section {i}: Device model X{i} supports firmware 2.{i}; reset by holding power for {i + 5} seconds."
    for i in range(1, 120)
)

# Tools render FIRST, so their definitions must be deterministic too: build them
# once, in a fixed order. sort_keys=True matters if you serialise schemas yourself.
TOOLS = [
    {
        "name": "lookup_order",
        "description": "Look up an order by its order number and return status and items.",
        "input_schema": {
            "type": "object",
            "properties": {"order_number": {"type": "string"}},
            "required": ["order_number"],
        },
    }
]


# ---------------------------------------------------------------------------
# Request layout with an explicit breakpoint.
#
#   tools                      ┐
#   system: role + manual      ┘ <- cache_control here: everything above is cached
#   messages: user question       (changes every call, never cached)
#
# The breakpoint goes on the LAST block of the stable part. The cache entry covers
# the whole prefix up to and including that block. Use extra breakpoints (max 4)
# when parts change at different rates, e.g. after the tools, after the documents,
# and after the conversation history so far.
# ---------------------------------------------------------------------------
def build_request(question: str, ttl: str | None = None) -> dict:
    cache_control = {"type": "ephemeral"} if ttl is None else {"type": "ephemeral", "ttl": ttl}
    return {
        "model": MODEL,
        "max_tokens": 1000,
        "tools": TOOLS,
        "system": [
            {"type": "text", "text": "You are a support engineer. Answer from the manual."},
            {"type": "text", "text": f"<manual>\n{MANUAL}\n</manual>", "cache_control": cache_control},
        ],
        "messages": [{"role": "user", "content": question}],
    }


# ---------------------------------------------------------------------------
# A pre-flight lint for the mistakes that silently break caching. It checks the
# prefix for volatile values and for a prefix that is too short. Running a check
# like this in CI catches the "why is cache_read_input_tokens always 0?" bug
# before it reaches your bill.
# ---------------------------------------------------------------------------
def lint_prefix(request: dict) -> list[str]:
    problems = []
    prefix = json.dumps(request["tools"], sort_keys=True) + json.dumps(request["system"], sort_keys=True)
    for marker in ("2024-", "2025-", "2026-", "request_id", "uuid"):
        if marker in prefix:
            problems.append(f"volatile value '{marker}' inside the cached prefix")
    if len(prefix) // 4 < MIN_CACHEABLE_TOKENS:
        problems.append("prefix is below the minimum cacheable length: it will not be cached (no error is raised)")
    if not any("cache_control" in block for block in request["system"]):
        problems.append("no cache_control breakpoint on the system blocks")
    return problems


def cost_model(prefix_tokens: int, calls: int, write: float = WRITE_5M) -> None:
    without = prefix_tokens * calls
    with_cache = prefix_tokens * write + prefix_tokens * READ * (calls - 1)
    print(f"  {calls:>3} calls x {prefix_tokens:,}-token prefix: "
          f"{without:,.0f} token-equivalents uncached vs {with_cache:,.0f} cached "
          f"({1 - with_cache / without:.0%} saved)" if with_cache < without else
          f"  {calls:>3} call  x {prefix_tokens:,}-token prefix: {with_cache:,.0f} vs {without:,.0f} uncached "
          f"(a single call pays the {WRITE_5M}x write premium and never reads the cache)")


def run_live() -> None:
    import anthropic

    client = anthropic.Anthropic()
    for question in ("How do I reset model X7?", "Which firmware does model X42 support?"):
        response = client.messages.create(**build_request(question))
        u = response.usage
        # 1st call: cache_creation_input_tokens > 0 (written).
        # 2nd call within the TTL: cache_read_input_tokens > 0 (hit).
        print(f"  {question!r}: write={u.cache_creation_input_tokens} read={u.cache_read_input_tokens} "
              f"uncached={u.input_tokens}")


if __name__ == "__main__":
    request = build_request("How do I reset model X7?")
    print("Prefix lint:", lint_prefix(request) or "OK - stable, long enough, breakpoint present")

    bad = build_request("How do I reset model X7?")
    bad["system"][0]["text"] += " Current time: 2026-12-22T10:15:00Z"
    print("Lint with a timestamp in the system prompt:", lint_prefix(bad))

    prefix_tokens = len(MANUAL) // 4
    print("\nCost model (5-minute TTL):")
    for calls in (1, 2, 10, 100):
        cost_model(prefix_tokens, calls)

    if "--live" in sys.argv:
        print("\nLive:")
        run_live()
