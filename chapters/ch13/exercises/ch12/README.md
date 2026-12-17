# Chapter 12 exercise

A sample solution: `test_approved_models.py` fails the build if any agent uses a model that isn't on Wendlow Home's approved list, or one past the date it has to be replaced by.

- `APPROVED` is the list: each model name, with its replace-by date. Fill the dates in from Google's model versions and deprecations pages when you adopt a model.
- `agents_in` finds every agent in the workflow, plus the calculator, which is offered to the refund agent as a tool and so isn't on the graph. The test expects five: the classifier, the three specialists and the calculator.
- `model_names` looks inside a `FallbackModel`, so the general agent's backup model is checked too.

To see it fail, change `FAST` in `wendlow_support/models.py` in your copy of the bot (in `my-work`) to a model that isn't on the list, such as `gemini-2.0-flash-lite`. The test then stops with:

```text
AssertionError: classifier uses unapproved model gemini-2.0-flash-lite
```

Run the test from the chapter folder (`~/agents-on-rails/chapters/ch12`), with no API key needed:

```bash
python -m pytest -q exercises/ch12
```
