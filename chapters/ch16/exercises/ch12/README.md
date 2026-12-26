# Chapter 12 exercise

A sample solution: `test_approved_models.py` fails the build if any agent uses a model that isn't on Wendlow Home's approved list, or one that has reached the date it must be replaced by.

- `APPROVED` is the list: each model name, with its replace-by date. Choose dates well before the retirement dates on Google's pages.
- `agents_in` finds every agent in the workflow, and every agent offered to another one as a tool, such as the refund agent's calculator.
- `model_names` looks inside a `FallbackModel`, so the backup models are checked too.

**From 30 June 2027, this test fails, and so does a plain `pytest` in the repository.** That's what it's for: it's telling you to choose newer models. Until you do, it doesn't affect the bot.

To see it fail today, change `FAST` in `wendlow_support/models.py` in your copy of the bot (in `my-work`) to a model that isn't on the list, such as `gemini-2.0-flash-lite`. The test then stops with:

```text
AssertionError: classifier uses unapproved model gemini-2.0-flash-lite
```

Run the test from the chapter folder (`~/agents-on-rails/chapters/ch12`), with no API key needed:

```bash
python -m pytest -q exercises/ch12
```
