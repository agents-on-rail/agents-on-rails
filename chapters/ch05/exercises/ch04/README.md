# Chapter 4 exercise

A sample solution: `business_hours.py` holds the function node `check_business_hours`, and `test_business_hours.py` its unit tests.

The node notes in state whether Wendlow Home's support team is open (Monday to Friday, 9 a.m. to 6 p.m., in UTC to keep it short), as `team_open`, and passes the message on unchanged. It takes the time as a parameter, `now`, so the tests can give it a fixed Monday morning and a Sunday instead of today's clock.

To add it to your copy of the workflow:

1. Import it in `wendlow_support/agent.py`, and put it in the tuple in `edges`, between `identify_customer` and `support_agent`.
2. Add a line such as `Team open: {team_open?}` to the support agent's instruction in `wendlow_support/agents.py`, and tell the agent what to say when it's `False`.

Run its tests from the chapter folder (`~/agents-on-rails/chapters/ch04`), with no API key needed:

```bash
python -m pytest -q exercises/ch04
```
