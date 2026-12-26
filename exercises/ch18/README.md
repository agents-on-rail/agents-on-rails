# Chapter 18 exercise

A sample solution: a one-page report of the agent register, for the leadership team.

- `test_register_report.py` holds both the function and its test.
- `register_report()` returns one line per agent in `REGISTRY`: name, owner, risk, status, and what it can change ("nothing" for a read-only agent). The riskiest agents come first; agents with the same risk are sorted by name.
- The file imports the three Apps (support, sales and stock), without using them. `build_app()` registers each App as it is built, so importing them is what fills the register.
- The test checks that the support bot comes first, as the only high-risk agent, and that the stock agent changes nothing.

The test calls no model and needs no key. Run it from the chapter folder (`~/agents-on-rails/chapters/ch18`):

The `-s` lets `pytest` show the report, which the test prints:

```bash
python -m pytest -q -s exercises/ch18
```
