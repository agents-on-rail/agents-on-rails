"""Function nodes: steps of the workflow that run every time (Chapter 4 onwards)."""

from __future__ import annotations

import re

from google.adk import Context, Event
from google.genai import types

from services import customers, orders, tickets

from .archive import file_in_memory, save_ticket_copy
from .callbacks import CARD
from .policy import dollars
from .tools import waiting_refunds

ORDER_ID = re.compile(r"\bWH-\d{5}\b", re.IGNORECASE)


def message_text(node_input) -> str:
    """The plain text of whatever reached this node, with card numbers masked (Chapter 6)."""
    if isinstance(node_input, types.Content):
        text = " ".join(p.text for p in node_input.parts or [] if p.text)
    else:
        text = "" if node_input is None else str(node_input)
    return CARD.sub(r"[card ending \1]", text)


# [start:refund-news]
def refund_news(state) -> str:
    """What the customer is waiting for, and what was last decided (Chapter 14)."""
    news = [
        f"{dollars(w['amount'])} on order {w['order_id']} is waiting for a supervisor."
        for w in waiting_refunds(state).values()
    ]
    if last := state.get("last_refund_decision"):
        news.append(f'Last decision, on order {last["order_id"]}: "{last["told"]}"')
    return " ".join(news)


# [end:refund-news]


# [start:identify-customer]
def identify_customer(ctx: Context, node_input: types.Content) -> Event:
    """Always: work out who is writing, and which of *their* orders they mean."""
    text = message_text(node_input)
    state: dict = {"request_text": text, "refund_news": refund_news(ctx.state)}
    state["pending_refund"] = None  # an earlier run may have stopped before it asked
    account = customers.get_account(ctx.user_id) or {}  # {} for an unknown user
    state["user:customer_name"] = account.get("name")
    state["user:region"] = account.get("region")
    if numbers := ORDER_ID.findall(text):
        # An unknown number, or someone else's, clears the last order.
        theirs = [n for n in numbers if orders.get_order_for(ctx.user_id, n)]
        state["order_id"] = theirs[0].upper() if theirs else None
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
async def log_ticket(ctx: Context, node_input: str | None, request_text: str) -> Event:
    """Always: log a ticket, and file the conversation in the customer's memory."""
    open_tickets = list(ctx.state.get("user:open_tickets", []))  # a copy
    reply = message_text(node_input)  # empty if it was blocked
    ticket = tickets.create_ticket(
        customer=ctx.state.get("user:customer_name"),
        order_id=ctx.state.get("order_id"),
        request=request_text,  # what the customer wrote
        summary=reply,
        taken=open_tickets,  # never reuse an ID this customer already holds
        run_id=ctx.invocation_id,  # a resumed run keeps its ticket (Chapter 13)
        decision=ctx.state.get("temp:decision"),  # a supervisor's (Chapter 14)
    )
    if ticket["ticket_id"] not in open_tickets:
        open_tickets.append(ticket["ticket_id"])
    await save_ticket_copy(ctx, ticket)  # Khushi's copy, kept with the conversation
    await file_in_memory(ctx)  # so that later conversations can find this one
    return Event(
        state={
            "last_ticket": ticket["ticket_id"],
            "last_reply": reply,
            "user:open_tickets": open_tickets,
        }
    )


# [end:log-ticket]
