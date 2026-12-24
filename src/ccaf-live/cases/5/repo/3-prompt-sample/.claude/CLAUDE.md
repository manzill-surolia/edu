<!--
The team's test standards: the prompt the sample of five improves.
  - For: saying what a good test is in this project.
  - Loaded by: Claude Code, by itself, e.g. for /generate-tests-ci.
  - A batch request loads no file, so refine/standards.py puts this
    text into every request, without the notes for people.
  - Parts: what every test looks like, then a section for each problem
    the checks found: Fixtures, Existing tests, Edge cases, Examples.
  - The run starts without the sections and adds one when needed.
-->
# Test standards for billing

Write one `unittest` file for a pull request, with one to three tests. A test makes its data, calls the changed function
and compares the result. Its name says what must be true. No snapshots, and no tests of Python itself.

## Fixtures

Make every user, order and invoice with a function of `billing/tests/fixtures.py`. Never use the classes `User`, `Order`
and `Invoice` in a test, and no mocks: a new field in a class would break every test that builds its own.

- `create_user(password="right-password")`
- `create_order(created_at="2025-01-15T12:00:00+00:00")`, with the time zone of the customer
- `create_invoice(amount="100.00")`, an open invoice

```python
invoice = Invoice("I-7", Decimal("80.00"))  # WRONG
invoice = create_invoice(amount="80.00")    # RIGHT
```

## Existing tests

`billing/tests/test_everyday.py` has these tests. Don't write them again, and not with other values either. Test only what
the pull request changes.

- `test_right_password_gives_a_token`
- `test_wrong_password_gives_none`
- `test_half_of_an_invoice_goes_back`
- `test_a_payment_marks_the_invoice_as_paid`
- `test_the_report_lists_the_orders_of_the_day`
- `test_an_invoice_is_booked_as_a_sale`

## Edge cases

Test the case that the pull request was made for. In billing it is usually one of these:

- Rounding: an amount that doesn't come out even.
- Time zones: an order belongs to the day of the office, not to the day of the customer.
- Negative amounts: money that goes back.
- Twice: the same invoice paid a second time.
- Limits: the last try that works and the first one that doesn't, both in one test.

<!-- Step 5: Give concrete input/output examples when prose descriptions are interpreted inconsistently.

"Test rounding" leaves the values open: a tenth of 20.00 is 2.00 with the old code and with the new, so a test with those values passes both times and finds nothing, however good its name is. An example with values the old code gets wrong, like a third of 20.00 that must be 6.67 and not 6.666, shows what the words left open.

Good practice: When Claude reads a rule more than one way, add an input and output example with values that only the right reading gets right.
Bad practice: Leaving it as prose ("test rounding") lets Claude pick values that give the same result with old and new code, so the test proves nothing.

So when a kind of problem comes back despite its words, refine(client, sample, log) adds this section, which standards(sections) in refine/standards.py puts into the prompt.
-->
<!-- The first line is the rule; each example below gives an input and the output that only the new code gives. -->
## Examples
Choose values that give another result without the pull request.

- Rounding, with 2 decimals: `refund(create_invoice(amount="20.00"), "0.3333")` is `Decimal("6.67")`, the old code says
  6.666. A tenth of 20.00 is a bad choice: 2.00 is right with both.
- Time zones, for an office in UTC+2: an order from `2025-03-01T23:30:00+00:00` is in the report of `2025-03-02`. An order
  from noon is a bad choice: it is the same day in both places.
- Negative amounts: `book(create_invoice(amount="-50.00"))["type"]` is `"refund"`.
- Twice: after `pay(invoice, "80.00")`, a second `pay(invoice, "80.00")` raises `ValueError`.
- Limits, for 3 tries: after 2 wrong passwords the right one still works. After 3 it raises `PermissionError`.
