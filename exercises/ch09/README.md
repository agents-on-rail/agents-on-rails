# Chapter 9 exercise

A sample solution, in `files.py`:

- `list_my_photos(tool_context)` returns the names of the photos in this conversation, so the refund agent can tell the customer which ones it has. It leaves out the bot's own ticket copies, because they aren't photos.
- `has_usable_photo(tool_context)` works like `_has_photo` in `wendlow_support/tools.py`, but ignores photos smaller than 1 KB (`MIN_PHOTO_BYTES`).

The sample adds `has_usable_photo` beside `_has_photo` instead of changing it, so the bot's own code stays as the book shows it. To make the change in your copy of the bot, give `_has_photo` the same size check, and add `list_my_photos` to the refund agent's `tools` in `wendlow_support/agents.py`.

`test_files.py` checks both functions with a small pretend tool context, so it needs no artifact service, no model and no API key. Run the tests from the chapter folder (`~/agents-on-rails/chapters/ch09`):

```bash
python -m pytest -q exercises/ch09
```
