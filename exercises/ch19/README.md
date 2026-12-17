# Chapter 19 exercise

A sample solution: retire an agent properly, not just switch it off.

- `retire.py` has two functions.
- `retirement_plan(record, callers)` returns the steps, in order. It starts with one step for each agent that calls this one (for example over A2A): tell its owners and switch it to an alternative. Then come pausing the agent and confirming there's no traffic, removing its deployment and agent card, and disabling its service account. Next is one step for each kind of data in its register entry, kept or deleted as the retention policy says. It ends with keeping the audit record and marking the agent retired.
- `retire(record)` makes the last move in the register. The lifecycle (`wendlow_platform/lifecycle.py`) would let a live agent go straight to `retired`, but `retire()` pauses it first, as the retirement steps do: stop the traffic, then retire.
- `test_retire.py` checks the order of the plan, and that a live agent ends up retired in the register.

The tests call no model and need no key. Run them from the chapter folder (`~/agents-on-rails/chapters/ch19`):

```bash
python -m pytest -q exercises/ch19
```
