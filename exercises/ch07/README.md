# Chapter 7 exercise

A sample solution: `temp_state.py` and its tests, `test_temp_state.py`.

For the tests, the sample builds a small workflow of its own, `flow`: Chapter 7's `identify_customer`, then `measure`, which records `temp:message_length` for this turn only, then its own `log_ticket`, which flags messages longer than 500 characters as `[long message]` and adds the ticket to `user:open_tickets`. In your copy of the bot, you could record the length in `identify_customer` itself instead.

The tests check two things:

- A long message is flagged in the ticket's summary, and `temp:message_length` is not in the session's state after the turn: `temp:` keys are never saved.
- Two conversations for Ananya, saved in a `SqliteSessionService` file, carry her open tickets from the first to the second.

Run them from the chapter folder (`~/agents-on-rails/chapters/ch07`), with no API key needed:

```bash
python -m pytest -q exercises/ch07
```

On some versions of Python 3.12 (Ubuntu 24.04's is one), the second test also shows `DeprecationWarning`s. They're about ADK's own `SqliteSessionService`, and Python reports them inside `aiosqlite`, the library that runs its SQL. You can ignore them.
