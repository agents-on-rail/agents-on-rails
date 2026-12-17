# Chapter 8 exercise

A sample solution: `file_refunds.py` holds `file_in_memory`, an `after_agent_callback` that files the conversation in memory with `callback_context.add_session_to_memory()`, and `refund_agent_with_memory`, a copy of the refund agent with it attached. The two sentences comparing the designs are at the end of the file.

To use it in your copy of the bot, give the refund agent `after_agent_callback=file_in_memory` in `wendlow_support/agents.py`, and remove the `try` block that calls `add_session_to_memory()` from `log_ticket` in `wendlow_support/nodes.py`.

`test_file_refunds.py` checks both halves, with scripted models and an `InMemoryMemoryService`:

- a refund conversation is filed: `search_memory` finds it;
- a general conversation isn't: `search_memory` finds nothing.

Run the tests from the chapter folder (`~/agents-on-rails/chapters/ch08`), with no API key needed:

```bash
python -m pytest -q exercises/ch08
```
