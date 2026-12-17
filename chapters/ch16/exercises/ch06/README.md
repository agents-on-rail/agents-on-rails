# Chapter 6 exercise

A sample solution: `callbacks.py` holds two callbacks for the refund agent, and `test_callbacks.py` tests them with a scripted model.

- `record_refund`, an `after_tool_callback`, adds each successful refund to `refunds_issued` in state, with its refund ID and amount. It returns `None`, so the tool's result is never changed.
- `refund_guard_with_window`, a `before_tool_callback`, runs Chapter 6's `refund_limit_guard` first, then refuses refunds for orders delivered more than `RETURN_WINDOW_DAYS` (30) days ago. Like the limit guard, it fails closed: an order it can't find is refused too.

To attach them, in your copy's `wendlow_support/agents.py`, give the refund agent `after_tool_callback=record_refund`, and `before_tool_callback=refund_guard_with_window` in place of `refund_limit_guard`.

Run the tests from the chapter folder (`~/agents-on-rails/chapters/ch06`), with no API key needed:

```bash
python -m pytest -q exercises/ch06
```
