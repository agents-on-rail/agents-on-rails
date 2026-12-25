"""Chapter 7 exercise: a temp: key that lives for one turn only."""

from google.adk import Context, Event, Workflow

from services import tickets
from wendlow_support.nodes import identify_customer


def measure(request_text: str) -> Event:
    """Record the message length for this turn only."""
    return Event(state={"temp:message_length": len(request_text)})


def log_ticket(ctx: Context, request_text: str) -> Event:
    summary = request_text
    if ctx.state.get("temp:message_length", 0) > 500:
        summary = "[long message] " + summary
    ticket = tickets.create_ticket(ctx.state.get("user:customer_name"), None, summary)
    open_tickets = list(ctx.state.get("user:open_tickets", []))
    open_tickets.append(ticket["ticket_id"])
    return Event(state={"user:open_tickets": open_tickets})


flow = Workflow(name="temp_demo", edges=[("START", identify_customer, measure, log_ticket)])
