# Chapter 3 exercise

A sample solution: `delivery_area.py` holds the tool `check_delivery_area(country)`, and `test_delivery_area.py` its unit test.

The FAQ only says that Wendlow Home delivers to *the UK, the US, most of the EU and India*, so the list of EU countries in `delivery_area.py` is the sample's own choice. A misspelled or unknown country gets `"unknown"`, never a guess.

To add the tool to your agent, import it in your copy's `wendlow_support/agent.py` and add `check_delivery_area` to the agent's `tools=[…]` list.

Run its test from the chapter folder (`~/agents-on-rails/chapters/ch03`), with no API key needed:

```bash
python -m pytest -q exercises/ch03
```
