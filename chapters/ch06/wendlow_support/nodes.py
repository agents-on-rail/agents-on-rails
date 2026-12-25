"""Function nodes: steps of the workflow that run every time (Chapter 4 onwards)."""

from __future__ import annotations

import re

from google.adk import Context, Event
from google.genai import types

from services import orders, tickets

from .callbacks import CARD

ORDER_ID = re.compile(r"\bWH-\d{5}\b", re.IGNORECASE)


def message_text(node_input) -> str:
    """The plain text of whatever reached this node, with card numbers masked (Chapter 6)."""
    if isinstance(node_input, types.Content):
        text = " ".join(p.text for p in node_input.parts or [] if p.text)
    else:
        text = "" if node_input is None else str(node_input)
    return CARD.sub(r"[card ending \1]", text)


# [start:identify-customer]
def identify_customer(node_input: types.Content) -> Event:
    """Always: find the order the customer mentions, before any agent sees the message."""
    text = message_text(node_input)
    state = {"request_text": text}
    found = ORDER_ID.search(text)
    if found:  # a number with no order behind it clears the notes from earlier messages
        order = orders.get_order(found.group(0)) or {}
        state |= {"order_id": order.get("order_id"), "customer_name": order.get("customer")}
    return Event(state=state)


# [end:identify-customer]


# [start:route-request]
ROUTES = {"refund", "technical", "general"}


def route_request(node_input: dict | None) -> Event:
    """Always: turn the classifier's answer into a route."""
    category = (node_input or {}).get("category")  # None if the reply was empty
    return Event(route=category if category in ROUTES else "general")


# [end:route-request]


# [start:log-ticket]
def log_ticket(ctx: Context, node_input: str | None, request_text: str) -> Event:
    """Always: record the message and reply as a ticket, whatever the agent did."""
    reply = message_text(node_input)  # empty if it was blocked
    ticket = tickets.create_ticket(
        customer=ctx.state.get("customer_name"),
        order_id=ctx.state.get("order_id"),
        request=request_text,  # what the customer wrote
        summary=reply,
    )
    return Event(state={"last_ticket": ticket["ticket_id"], "last_reply": reply})


# [end:log-ticket]
