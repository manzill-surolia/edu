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

<!-- Step 1: Define explicit severity criteria with concrete code examples for each severity level.

Told only "rate it high, medium or low", Claude has to guess what high means in this shop, so the same crash on an empty list can be high in one run and medium in the next. One real line of code per level gives it something to hold a new line against: refunding order.total * 100 when the total is already in cents is plainly wrong money, so high.

Good practice: Define each severity level with a short rule and one real line of code, so Claude compares new code with examples instead of guessing what "high" means.
Bad practice: Writing only "rate it high, medium or low": each run guesses what the levels mean, so the same bug comes back high in one run and medium in the next.

So each level gets a short rule and one line of shop code. load_rules() reads this file, and ask(prompt, schema, replay, stdin, review_rules=True) adds it to the system prompt, as review/severity.py does for its second pair of runs.
-->
<!-- high is about harm: money, data or security, as in a refund that multiplies cents by 100 once more. -->
- high: wrong money, lost data or a security hole. `refund(order.total * 100)  # total is already in cents`
<!-- medium is an edge case or a loud failure: dividing by len(times) crashes only when the list is empty. -->
- medium: wrong in an edge case, or fails loudly. `average = sum(times) / len(times)  # times can be empty`
<!-- low works today but misleads: a constant named for retries that is used as seconds. -->
- low: works today, will mislead the next developer. `MAX_RETRIES = 3  # used as the timeout in seconds`

<!-- Step 2: Create 2-4 targeted few-shot examples for ambiguous scenarios, in the format location, issue, severity, suggested fix.

Rules alone leave the hard cases open: is a receipt that silently never goes out high or medium? A worked example settles it and says why it is not the level next to it ("Not high: the payment itself is correct"), and Claude can carry that reason over to code it has never seen. The first two also show the parts we want in every comment, a location, the issue, a severity and a fix, so each comment is actionable feedback a developer can act on.

Good practice: Add 2-4 worked examples of the borderline cases, each with its reason ("not high: the payment is correct"), so Claude can carry the reason over to new code.
Bad practice: Giving examples of easy cases only, or without a reason: Claude copies how they look and still guesses on the borderline code where it matters.

So the rules end with three examples, a medium, a high and one where a reviewer should say nothing, and load_rules() reads them with the rest of REVIEW.md, so every run that gets the rules gets the examples too.
-->
<examples>
<!-- A medium: an error swallowed in silence, and why it is not high. -->
<example>
<code>try: send_receipt(order)
except Exception: pass</code>
<location>shop/orders.py:31</location>
<issue>The customer never gets the receipt and nobody finds out.</issue>
<severity>medium</severity>
<why>Not high: the payment itself is correct.</why>
<fix>Log the error and send the receipt again later.</fix>
</example>
<!-- A high: the normal path charges every order three times, and why it is not medium. -->
<example>
<code>for attempt in range(3): gateway.charge(card, amount)</code>
<location>shop/orders.py:44</location>
<issue>Every order is charged three times.</issue>
<severity>high</severity>
<why>Not medium: this is the normal path, not an edge case.</why>
<fix>Leave the loop after the first charge that succeeds.</fix>
</example>
<!-- An acceptable code pattern, not a genuine issue: a deliberate fallback that names who decided it gets severity none. -->
<example>
<code>rate = RATES.get(country, DEFAULT_RATE)  # finance: unknown countries use the default rate</code>
<severity>none</severity>
<why>The fallback is deliberate and says who decided it. Without that note it would be medium.</why>
</example>
</examples>
