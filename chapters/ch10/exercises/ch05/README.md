# Chapter 5 exercise

A sample solution: `account_route.py` adds a fourth route, `"account"`, and `test_account_route.py` tests it with scripted models.

The sample doesn't change `wendlow_support`. It builds its own copy of the workflow with `build(account_in_map)`, using the bot's other agents and nodes:

- `build(True)`: `account_agent` is in the routing map, with an edge to `log_ticket`. An `"account"` classification reaches it, and the conversation is logged.
- `build(False)`: the map has no `"account"` entry, so `DEFAULT_ROUTE` sends the message to `general_agent`, and it's still logged. The edge from `account_agent` is left out too: an agent that no route leads to can't be reached from `"START"`, and ADK refuses to build the workflow.

The test runs both versions and checks which agent answers. Run it from the chapter folder (`~/agents-on-rails/chapters/ch05`), with no API key needed:

```bash
python -m pytest -q exercises/ch05
```
