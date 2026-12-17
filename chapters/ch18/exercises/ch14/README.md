# Chapter 14 exercise

A sample solution: `confirm.py` makes the refund agent ask the customer to confirm any refund over $100 before it's issued.

- `needs_confirmation` looks at the refund's arguments. It returns `True` for an amount over `100.00`, and also for an amount it can't read, so a confusing amount is never paid without asking.
- `confirmed_refund` wraps `issue_refund` in `FunctionTool(..., require_confirmation=needs_confirmation)`.
- `refund_agent_with_confirmation` is a copy of the refund agent with `confirmed_refund` in place of `issue_refund`. The bot itself is unchanged.

`test_confirm.py` runs that agent with a scripted model (no Gemini, no API key):

- Ethan's $89.00 kettle refund goes through without a confirmation.
- A $450.00 refund on Sofía's order pauses with `adk_request_confirmation` and pays nothing.

A $2,299.00 refund never asks Sofía at all. The refund-limit guard runs first, stops it, and leaves it for a supervisor, as in the chapter.

Run the tests from the chapter folder (`~/agents-on-rails/chapters/ch14`):

```bash
python -m pytest -q exercises/ch14
```
