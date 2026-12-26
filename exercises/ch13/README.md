# Chapter 13 exercise

A sample solution: `ticket_client.py` holds `ask_with_ticket`, a version of `ask` from `wendlow_support/client.py` that also returns the ticket ID.

It chooses the replies with `for_customer`, as `ask` does: final text responses from the specialists, without thoughts. To keep it short, it leaves out what `ask` does when a run fails. As the events go by, it also looks at each one's state changes, `event.actions.state_delta`. When `log_ticket` records a ticket, its event carries `last_ticket`, so the function picks the ID up from the stream itself, without loading the session afterward. That saves a call, and it works even when the session lives in a database on another machine.

`test_ticket_client.py` runs a scripted bot as Ethan (no model, no API key), and checks that the reply is `["technical reply"]` and that the ticket ID starts with `T-`.

Run the test from the chapter folder (`~/agents-on-rails/chapters/ch13`):

```bash
python -m pytest -q exercises/ch13
```
