# Chapter 8 exercise

A sample solution: `file_refunds.py` holds `file_refund_chat`, an `after_agent_callback` that files the conversation with the book's own `file_in_memory`, and `refund_agent_with_memory`, a copy of the refund agent with it attached. The two sentences comparing the designs are at the end of the file.

To use it in your copy of the bot, give the refund agent `after_agent_callback=file_refund_chat` in `wendlow_support/agents.py`, and remove the line `await file_in_memory(ctx)` from `log_ticket` in `wendlow_support/nodes.py`.

`test_file_refunds.py` runs the refund agent on its own, with a scripted model and an `InMemoryMemoryService`:

- a refund conversation is filed: `search_memory` finds it;
- when the memory service is down, the customer still gets the reply.

It doesn't check that general conversations are no longer filed. That depends on the line you removed, so it's a test for your own copy, as the chapter describes.

Run the tests from the chapter folder (`~/agents-on-rails/chapters/ch08`), with no API key needed:

```bash
python -m pytest -q exercises/ch08
```
