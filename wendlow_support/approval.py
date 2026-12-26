"""A supervisor approves refunds that the guard stopped (Chapter 14)."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, Any

from google.adk import Context, Event
from google.adk.events import RequestInput
from google.adk.tools import FunctionTool
from google.genai import types
from pydantic import BaseModel, StringConstraints, ValidationError

from .callbacks import paid_before
from .nodes import log_ticket, message_text
from .policy import dollars
from .tools import NO_STORAGE, issue_refund, refund_partial_return, waiting_refunds

# [start:decision]
# In production: a group in your identity system, not a set in code.
SUPERVISORS = {"khushi"}


Name = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True)]


class Decision(BaseModel):
    """What the supervisor sends back."""

    approved: bool
    supervisor: Name  # trimmed, and in lower case
    note: str | None = None


def may_decide(name: str, customer: str) -> bool:
    """A supervisor, and never the customer whose refund it is."""
    return name in SUPERVISORS and name != customer.strip().lower()


# [end:decision]


# [start:ask-supervisor]
def same_refund(a: dict, b: dict) -> bool:
    return all(a.get(k) == b[k] for k in ("order_id", "amount"))


async def ask_supervisor(ctx: Context, node_input: Any, request_text: str = ""):
    """If the guard stopped a refund, ask a supervisor about it, once."""
    pending = ctx.state.get("pending_refund")
    if pending:
        ctx.state["pending_refund"] = None  # the guard's note is used once
    waiting = waiting_refunds(ctx.state).values()
    if not pending or any(same_refund(w, pending) for w in waiting):
        yield Event(output=node_input)  # nothing to ask, or already asked
        return
    # What this run is waiting for, under a key of its own: runs can overlap.
    ctx.state[f"refund_waiting:{ctx.invocation_id}"] = pending
    yield await log_ticket(ctx, node_input, request_text)  # not only at the end
    details = {
        **pending,  # what was stopped, exactly as the guard recorded it
        "customer": ctx.state.get("user:customer_name"),
        "customer_wrote": request_text,
    }
    last = ctx.state.get("last_refund_decision") or {}
    if same_refund(last, pending):  # they are asking again
        details["decided_before"] = last["decision"]
    amount, order_id = dollars(pending["amount"]), pending["order_id"]
    yield RequestInput(
        message=f"Approve a refund of {amount} on order {order_id}?",
        payload=details,
        response_schema=Decision,
    )


# [end:ask-supervisor]

# [start:settle-refund]
REFUND_TOOLS = {
    "issue_refund": issue_refund,
    "refund_partial_return": refund_partial_return,
}


def reply(text: str, **state) -> Event:
    """A message the customer will see, and the state changes that go with it."""
    content = types.Content(role="model", parts=[types.Part(text=text)])
    return Event(output=text, content=content, state=state)


async def settle_refund(ctx: Context, node_input: Any):
    """Carry out the supervisor's decision, if it is a valid one."""
    key = f"refund_waiting:{ctx.invocation_id}"
    pending = ctx.state.get(key)  # what this supervisor saw
    if not pending and isinstance(node_input, dict):  # a decision, too late
        yield reply("That refund request was canceled. Nothing was refunded.")
        return
    if not pending:
        yield Event(output=message_text(node_input))  # nobody was asked
        return
    try:
        decision = Decision.model_validate(node_input)
        valid = may_decide(decision.supervisor, ctx.user_id)
    except ValidationError:
        decision, valid = None, False
    signed = decision.model_dump() if decision else {}
    signed["decided_at"] = datetime.now(UTC).isoformat(timespec="seconds")
    ctx.state["temp:decision"] = signed  # for the ticket

    def settled(text: str, outcome: Any) -> Event:
        """The outcome, saved together with the end of the wait."""
        record = {"decision": signed, "outcome": outcome, "told": text}
        ended = {key: None, "last_refund_decision": {**pending, **record}}
        return reply(text, **ended)

    if not valid:
        text = (
            "Nothing has been refunded: the decision on your refund didn't come "
            "from someone who can make it. Please ask us again."
        )
        yield settled(text, "invalid")
        return
    # If an approval was cut off after paying, it's too late to decline.
    paid = paid_before(pending["tool"], pending["args"], pending["amount"], ctx)
    if not decision.approved and not paid:
        text = (
            "Our team has reviewed your request and could not approve this "
            "refund. A colleague will email you with the reasons."
        )
        yield settled(text, "declined")
        return
    # Raise the limit, for this run only, to the total the supervisor saw.
    earlier = Decimal(pending.get("already_refunded", 0))
    ctx.state["temp:approved_total"] = str(earlier + Decimal(pending["amount"]))
    # As ADK calls it: extra arguments are dropped, missing ones reported.
    tool = FunctionTool(REFUND_TOOLS[pending["tool"]])
    result = await tool.run_async(args=pending["args"], tool_context=ctx)
    if result == NO_STORAGE:  # it may work in a minute: keep waiting
        raise RuntimeError("the photo can't be opened: approve it again later")
    if result.get("status") == "refunded":
        amount, refund_id = dollars(result["amount"]), result["refund_id"]
        text = f"Good news: your refund of {amount} is approved ({refund_id})."
    else:
        text = (
            "Your refund was approved, but it could not be issued: something "
            "about the order has changed. Please ask us again."
        )
    yield settled(text, result)


# [end:settle-refund]
