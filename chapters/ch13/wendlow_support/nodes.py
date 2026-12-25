"""Function nodes: steps of the workflow that run every time (Chapter 4 onwards)."""

from __future__ import annotations

import logging
import re

from google.adk import Context, Event
from google.genai import types

from services import customers, orders, tickets

ORDER_ID = re.compile(r"\bWH-\d{5}\b", re.IGNORECASE)


def message_text(node_input) -> str:
    """The plain text of whatever reached this node."""
    if isinstance(node_input, types.Content):
        return " ".join(p.text for p in node_input.parts or [] if p.text)
    return "" if node_input is None else str(node_input)


# [start:identify-customer]
def identify_customer(ctx: Context, node_input: types.Content) -> Event:
    """Always: work out who is writing, and which of *their* orders they mean."""
    text = message_text(node_input)
    state: dict = {"request_text": text}
    account = customers.get_account(ctx.user_id)
    if account:
        state |= {"user:customer_name": account["name"], "user:region": account["region"]}
    found = ORDER_ID.search(text)
    order = orders.get_order(found.group(0)) if found else None
    if order and account and order["customer"] == account["name"]:
        state["order_id"] = order["order_id"]
    return Event(output=text, state=state)


# [end:identify-customer]


def ticket_text(ticket: dict) -> str:
    """A plain-text copy of a ticket, kept with the session as an artifact."""
    return "\n".join(f"{k}: {v}" for k, v in ticket.items())


# [start:route-request]
ROUTES = {"refund", "technical", "general"}


def route_request(node_input: dict, request_text: str) -> Event:
    """Always: turn the classifier's answer into a route, and pass the message on."""
    category = node_input.get("category") if isinstance(node_input, dict) else None
    return Event(route=category if category in ROUTES else "general", output=request_text)


# [end:route-request]


# [start:log-ticket]
async def log_ticket(ctx: Context, node_input: str) -> Event:
    """Always: record the conversation as a ticket, and file it in the customer's memory."""
    open_tickets = list(ctx.state.get("user:open_tickets", []))  # a new list, not the old one
    ticket = tickets.create_ticket(
        customer=ctx.state.get("user:customer_name"),
        order_id=ctx.state.get("order_id"),
        summary=message_text(node_input),
        taken=open_tickets,  # never reuse an ID this customer already holds
    )
    open_tickets.append(ticket["ticket_id"])
    # [start:save-ticket]
    await ctx.save_artifact(
        f"{ticket['ticket_id']}.txt",
        types.Part.from_bytes(data=ticket_text(ticket).encode(), mime_type="text/plain"),
    )
    # [end:save-ticket]
    # [start:add-to-memory]
    try:
        await ctx.add_session_to_memory()  # this conversation becomes searchable later
    except ValueError:
        pass  # no memory service configured (for example, in some tests)
    except Exception:  # memory is down: the ticket matters more, so note it and carry on
        logging.getLogger(__name__).exception("conversation not filed in memory")
    # [end:add-to-memory]
    return Event(state={"last_ticket": ticket["ticket_id"], "user:open_tickets": open_tickets})


# [end:log-ticket]
