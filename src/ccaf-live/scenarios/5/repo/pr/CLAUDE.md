# shop

Checkout library. Claude Code loads this file when it runs in this folder, in CI too.

- All money is whole cents (`int`), including every amount sent to the payment gateway.
- `qty` is checked (1 or more) by the API layer before it reaches `shop/`.

## Review criteria

Report only:
- **bug**: a named input gives a wrong result or a crash.
- **security**: a secret or card data is exposed, or untrusted input reaches a query or a command.
- **contract**: a function is used in a way that its docstring or its other callers contradict.

Do not report formatting, naming, missing comments, or anything the linter already checks.

Severity: **high** = wrong money, lost data or a security hole. **medium** = wrong in an edge case, or fails loudly.
**low** = works today but will mislead the next developer.

## Testing standards

- pytest, one behaviour per test, named `test_<function>_<behaviour>`.
- Use the `cart_items` fixture from `tests/conftest.py` instead of building a cart by hand.
- Worth testing: money arithmetic, unknown input, gateway failures. Not worth testing: constants and getters.
