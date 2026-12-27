# Chapter 20 exercise

A sample solution: the check that would have caught the incident before it started.

- The FAQ (`services/faq.json`) is data the agents read, so changing it can change what they promise. This test is meant to run in the pipeline on every change to it.
- `return_windows()` reads each question together with its answer. If the pair mentions returns, it collects every number of days in it.
- `test_faq_return_window_matches_policy` fails unless they all equal `RETURN_WINDOW_DAYS` in `wendlow_support/policy.py`, the window the refund tools enforce in code.
- `test_the_check_catches_the_incident` shows that it catches the January sale's "within 60 days".
- `test_the_question_can_be_what_mentions_returns` covers an answer such as "Yes, within 60 days", where only the question says *return*.

It reads digits followed by the word *days*, so "two months" and "sixty days" get past it. A person still has to read each change.

The tests call no model and need no key. Run them from the chapter folder (`~/agents-on-rails/chapters/ch20`):

```bash
python -m pytest -q exercises/ch20
```
