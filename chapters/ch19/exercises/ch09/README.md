# Chapter 9 exercise

A sample solution, in `files.py`:

- `list_my_files(tool_context)` returns the name and MIME type of each file in this conversation, so the refund agent can tell the customer which photos it has.
- `has_usable_photo(tool_context)` works like `_has_photo` in `wendlow_support/tools.py`, but ignores pictures smaller than 1 KB (`MIN_PHOTO_BYTES`).

The sample adds `has_usable_photo` beside `_has_photo` instead of changing it, so the bot's own code stays as the book shows it. To make the change in your copy of the bot (in `my-work`):

1. In `wendlow_support/tools.py`, give `_has_photo` the same size check as `has_usable_photo`: a picture counts only if `len(part.inline_data.data) >= 1024`.
2. In `wendlow_support/agents.py`, add `from exercises.ch09.files import list_my_files` at the top, and add `list_my_files` to the refund agent's `tools`.
3. Run all the tests. `test_damage_refund_with_photo_goes_through` in `tests/unit/test_artifacts.py` now fails, as it should: its fake photo is only 6 bytes. Make it bigger, for example `data=b"\xff\xd8" + b"x" * 2000`, and every test passes again.

`test_files.py` checks both functions with a small fake tool context that holds a few files, so it needs no artifact service, no model and no API key. Run the tests from the chapter folder (`~/agents-on-rails/chapters/ch09`):

```bash
python -m pytest -q exercises/ch09
```
