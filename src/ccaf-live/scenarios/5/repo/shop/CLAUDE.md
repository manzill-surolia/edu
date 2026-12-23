# shop

Checkout library. Claude Code loads this file when it runs in this folder or below it, in CI too.

- All money is whole cents (`int`), including every amount sent to the payment gateway.
- `qty` is checked (1 or more) by the API layer before it reaches `shop/`.

What a review reports, what it skips and how it sets the severity matters only for reviews, so it is in `REVIEW.md`.

## Testing standards

- pytest, one behaviour per test, named `test_<function>_<behaviour>`.
- Use the `cart_items` fixture from `tests/conftest.py` instead of building a cart by hand.
- Worth testing: money arithmetic, unknown input, gateway failures. Not worth testing: constants and getters.
