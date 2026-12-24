<!--
Rules for code reviews only.
  - Claude Code's /code-review and the managed Code Review read this
    file by themselves.
  - A claude -p run with its own prompt doesn't, so review/ and the
    workflow pass it in with --append-system-prompt, without these notes.
Parts: what to report, what to skip, one line of code per level, and
examples of hard cases.
-->
# Review instructions

For code reviews only. What every task needs to know about the shop, such as the money rules, is in `shop/CLAUDE.md`.

## Report only

- **bug**: a named input gives a wrong result or a crash.
- **security**: a secret or card data is exposed, or untrusted input reaches a query or a command.
- **contract**: a function is used in a way that its docstring or its other callers contradict.

## Skip

- Formatting, naming, missing comments, and anything the linter already checks.
- Generated files and `*.lock` files.

## Severity

<!-- Step 1: Give one real line of code per severity level.
     Why: then "high" is something to compare with, not a feeling.
-->
- high: wrong money, lost data or a security hole. `refund(order.total * 100)  # total is already in cents`
- medium: wrong in an edge case, or fails loudly. `average = sum(times) / len(times)  # times can be empty`
- low: works today, will mislead the next developer. `MAX_RETRIES = 3  # used as the timeout in seconds`

<!-- Step 2: Add examples for the cases that are hard to call.
     Why: the reason for each level carries over to code Claude hasn't seen.
     - Each says why it is not the neighbouring level.
     - They show the format: location, issue, severity, suggested fix.
     - The last one is a "say nothing".
-->
<examples>
<example>
<code>try: send_receipt(order)
except Exception: pass</code>
<location>shop/orders.py:31</location>
<issue>The customer never gets the receipt and nobody finds out.</issue>
<severity>medium</severity>
<why>Not high: the payment itself is correct.</why>
<fix>Log the error and send the receipt again later.</fix>
</example>
<example>
<code>for attempt in range(3): gateway.charge(card, amount)</code>
<location>shop/orders.py:44</location>
<issue>Every order is charged three times.</issue>
<severity>high</severity>
<why>Not medium: this is the normal path, not an edge case.</why>
<fix>Leave the loop after the first charge that succeeds.</fix>
</example>
<example>
<code>rate = RATES.get(country, DEFAULT_RATE)  # finance: unknown countries use the default rate</code>
<severity>none</severity>
<why>The fallback is deliberate and says who decided it. Without that note it would be medium.</why>
</example>
</examples>
