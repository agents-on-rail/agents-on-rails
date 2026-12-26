# Chapter 19 exercise

A sample solution: retire an agent properly, not just switch it off.

- `retire.py` has two functions.
- `retirement_plan(record, callers)` returns the steps, in order. It starts with one step for each agent that calls this one (for example over A2A): tell its owners and switch it to an alternative. Then come taking the agent off the website and waiting for a month without traffic, settling what still waits for a person, pausing it, removing its deployment and agent card, and disabling its service account. For each kind of data in its register entry, there's a step that checks the agent can no longer read it. That data belongs to other systems, so it isn't deleted. What the agent stored itself (sessions, artifacts and so on) is kept or deleted as the retention policy says. The plan ends with keeping the audit record and marking the agent retired.
- `retire(record)` makes the last move in the register. The lifecycle (`wendlow_platform/lifecycle.py`) would let a live agent go straight to `retired`, but `retire()` pauses it first, as the retirement steps do. The register is a record, not a switch: `retire()` stops nothing by itself.
- `test_retire.py` checks the order of the plan, that it never deletes data the agent only read, and that a live agent ends up retired in the register. The stock agent starts as a draft, so the test first puts a live copy in the register.

The tests call no model and need no key. Run them from the chapter folder (`~/agents-on-rails/chapters/ch19`):

```bash
python -m pytest -q exercises/ch19
```
