# Chapter 10 exercise

A sample solution: `test_partial_returns.py` quotes Ananya's returns with `quote_partial_return`, using her order `WH-10399` (five Pebble mugs at $15.00, with 10% off).

- `test_two_now_and_one_later` quotes two mugs ($25.65) and one mug ($12.82), and adds them: $38.47.
- `test_three_together_happen_to_match` quotes all three at once, which is also $38.47. Separately, the fees are $1.35 + $0.68 = $2.03. Together, the fee is $2.025, which rounds up to $2.03 too.
- `test_four_one_at_a_time_cost_two_cents` shows that they don't always match. Four mugs together give $51.30. One at a time, they give $51.28, because each fee is rounded up.

The sentence for the refund agent's instruction is kept in the test file as `SEPARATE_RETURNS`, so the bot's own code stays as the book shows it. To use it in your copy of the bot (in `my-work`), add it to the end of the refund agent's `instruction` in `wendlow_support/agents.py`, just before the closing `"""`:

```text
If the customer returns items at different times, quote each return separately
with quote_partial_return and add the refunds with the calculator, never in your head.
```

Run the tests from the chapter folder (`~/agents-on-rails/chapters/ch10`), with no API key needed:

```bash
python -m pytest -q exercises/ch10
```
