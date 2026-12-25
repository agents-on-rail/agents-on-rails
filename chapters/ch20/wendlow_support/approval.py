"""A supervisor approves refunds that the guard stopped (Chapter 14)."""

from __future__ import annotations

from typing import Any

from google.adk import Context, Event
from google.adk.events import RequestInput
from google.genai import types
from pydantic import BaseModel, ValidationError

from .nodes import message_text
from .tools import issue_refund, refund_partial_return

# [start:decision]
SUPERVISORS = {"khushi"}  # in production: a group in your identity system, not a set in code


class Decision(BaseModel):
    """What the supervisor sends back."""

    approved: bool
    supervisor: str
    note: str | None = None


# [end:decision]


# [start:ask-supervisor]
def same_refund(a: dict, b: dict) -> bool:
    return (a["order_id"], a["amount"]) == (b["order_id"], b["amount"])


async def ask_supervisor(ctx: Context, node_input: Any):
    """After the refund agent: if the guard stopped a refund, ask a supervisor, once."""
    pending = ctx.state.get("pending_refund")
    waiting = ctx.state.get("refunds_waiting") or {}  # what each waiting run asked for
    if not pending or any(same_refund(pending, w) for w in waiting.values()):
        yield Event(output=node_input)  # nothing to approve, or already asked: carry on
        return
    ctx.state["refunds_waiting"] = {**waiting, ctx.invocation_id: pending}
    yield RequestInput(
        message=f"Approve a refund of ${pending['amount']} on order {pending['order_id']}?",
        payload=pending,  # what was stopped, exactly as the guard recorded it
        response_schema=Decision,
    )


# [end:ask-supervisor]

# [start:settle-refund]
REFUND_TOOLS = {"issue_refund": issue_refund, "refund_partial_return": refund_partial_return}


def reply(text: str, **state) -> Event:
    """A message the customer will see, and the state changes that go with it."""
    content = types.Content(role="model", parts=[types.Part(text=text)])
    return Event(output=text, content=content, state=state)


async def settle_refund(ctx: Context, node_input: Any):
    """Carry out the supervisor's decision; refuse anything that is not a valid one."""
    waiting = dict(ctx.state.get("refunds_waiting") or {})
    pending = waiting.pop(ctx.invocation_id, None)  # the refund this supervisor was shown
    if not pending:
        yield Event(output=message_text(node_input))  # this run asked for no approval
        return
    try:
        decision = Decision.model_validate(node_input)
    except ValidationError:
        decision = None
    valid = (
        decision is not None
        and decision.supervisor in SUPERVISORS
        and decision.supervisor != ctx.user_id  # nobody approves their own refund
    )
    record = {**pending, "decision": decision.model_dump() if decision else None}
    if not (valid and decision.approved):
        yield reply(
            "Our team has reviewed your request and could not approve this refund. "
            "A colleague will email you with the reasons.",
            pending_refund=None,
            refunds_waiting=waiting,
            last_refund_decision={**record, "outcome": "declined" if valid else "invalid"},
        )
        return
    tool = REFUND_TOOLS[pending["tool"]]
    ctx.state["temp:approved_by"] = decision.supervisor  # lifts the limit, for this run only
    result = await tool(**pending["args"], tool_context=ctx)  # all the tool's other checks run
    if result.get("status") != "refunded":
        text = "Your refund was approved, but could not be issued yet: " + result.get("message", "")
    else:
        text = f"Good news: your refund of ${result['amount']} is approved ({result['refund_id']})."
    yield reply(
        text,
        pending_refund=None,
        refunds_waiting=waiting,
        last_refund_decision={**record, "outcome": result},
    )


# [end:settle-refund]
