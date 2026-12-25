"""A supervisor approves refunds that the guard stopped (Chapter 14)."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Annotated, Any

from google.adk import Context, Event
from google.adk.events import RequestInput
from google.adk.tools import FunctionTool
from google.genai import types
from pydantic import BaseModel, StringConstraints, ValidationError

from .nodes import message_text
from .tools import issue_refund, refund_partial_return

# [start:decision]
SUPERVISORS = {"khushi"}  # in production: a group in your identity system, not a set in code


class Decision(BaseModel):
    """What the supervisor sends back."""

    approved: bool
    supervisor: Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True)]
    note: str | None = None


# [end:decision]


# [start:ask-supervisor]
def same_refund(a: dict, b: dict) -> bool:
    return (a["order_id"], a["amount"]) == (b["order_id"], b["amount"])


async def ask_supervisor(ctx: Context, node_input: Any):
    """After the refund agent: if the guard stopped a refund, ask a supervisor, once."""
    pending = ctx.state.get("pending_refund")
    # What each waiting run asked for, under a key of its own: runs can overlap.
    waiting = [v for k, v in ctx.state.to_dict().items() if k.startswith("refund_waiting:") and v]
    if not pending or any(same_refund(pending, w) for w in waiting):
        yield Event(output=node_input)  # nothing to approve, or already asked: carry on
        return
    ctx.state[f"refund_waiting:{ctx.invocation_id}"] = pending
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


def approved_total(pending: dict) -> str:
    """How much of the order may be refunded in all, going by what the supervisor was shown."""
    try:
        return str(Decimal(pending.get("already_refunded", 0)) + Decimal(pending["amount"]))
    except InvalidOperation:  # not an amount: the tool will refuse it too
        return "0"


async def settle_refund(ctx: Context, node_input: Any):
    """Carry out the supervisor's decision; refuse anything that is not a valid one."""
    pending = ctx.state.get(f"refund_waiting:{ctx.invocation_id}")  # what this supervisor saw
    if not pending:
        yield Event(output=message_text(node_input))  # this run asked for no approval
        return
    ctx.state[f"refund_waiting:{ctx.invocation_id}"] = None  # settled, whatever happens next
    ctx.state["pending_refund"] = None
    try:
        decision = Decision.model_validate(node_input)
    except ValidationError:
        decision = None
    valid = (
        decision is not None
        and decision.supervisor in SUPERVISORS
        and decision.supervisor != ctx.user_id.strip().lower()  # nobody approves their own refund
    )
    record = {**pending, "decision": decision.model_dump() if decision else None}
    if not (valid and decision.approved):
        yield reply(
            "Our team has reviewed your request and could not approve this refund. "
            "A colleague will email you with the reasons.",
            last_refund_decision={**record, "outcome": "declined" if valid else "invalid"},
        )
        return
    tool = REFUND_TOOLS[pending["tool"]]
    ctx.state["temp:approved_total"] = approved_total(pending)  # lifts the limit, for this run only
    # Called as ADK calls it: extra arguments are dropped, missing ones are reported.
    result = await FunctionTool(tool).run_async(args=pending["args"], tool_context=ctx)
    if result.get("status") != "refunded":
        text = "Your refund was approved, but could not be issued yet. " + (
            "Please send us a photo of the damage, then ask again."
            if result.get("status") == "needs_photo"
            else "A colleague will email you to sort it out."
        )
    else:
        text = f"Good news: your refund of ${result['amount']} is approved ({result['refund_id']})."
    yield reply(
        text,
        last_refund_decision={**record, "outcome": result},
    )


# [end:settle-refund]
