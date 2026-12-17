"""Function nodes: steps of the workflow that run every time (Chapter 4 onwards)."""

from __future__ import annotations

import re

from google.adk import Context, Event
from google.genai import types

from services import orders, tickets

ORDER_ID = re.compile(r"\bWH-\d{5}\b", re.IGNORECASE)


def message_text(node_input) -> str:
    """The plain text of whatever reached this node."""
    if isinstance(node_input, types.Content):
        return " ".join(p.text for p in node_input.parts or [] if p.text)
    return "" if node_input is None else str(node_input)


# [start:identify-customer]
def identify_customer(node_input: types.Content) -> Event:
    """Always: find the order the customer mentions, before any agent sees the message."""
    text = message_text(node_input)
    found = ORDER_ID.search(text)
    order = orders.get_order(found.group(0)) if found else None
    state = {"order_id": order["order_id"], "customer_name": order["customer"]} if order else {}
    return Event(output=text, state=state)


# [end:identify-customer]


# [start:log-ticket]
def log_ticket(ctx: Context, node_input: str) -> Event:
    """Always: record the conversation as a ticket, whatever the agent did."""
    ticket = tickets.create_ticket(
        customer=ctx.state.get("customer_name"),
        order_id=ctx.state.get("order_id"),
        summary=message_text(node_input),
    )
    return Event(state={"last_ticket": ticket["ticket_id"]})


# [end:log-ticket]
