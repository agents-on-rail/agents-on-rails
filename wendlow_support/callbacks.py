"""Callbacks: checkpoints that run at fixed points, whatever the model decides (Chapter 6)."""

from __future__ import annotations

import logging
import re
from decimal import Decimal, InvalidOperation
from typing import Any

from google.adk.agents.callback_context import CallbackContext
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.tools.base_tool import BaseTool
from google.adk.tools.tool_context import ToolContext
from google.genai import types

from services import orders, payments

from .policy import REFUND_LIMIT, dollars, to_cents
from .tools import (
    already_paid,
    issue_problem,
    quote_partial_return,
    return_problem,
    returned_already,
)

log = logging.getLogger(__name__)
REFUND_TOOLS = {"issue_refund", "refund_partial_return"}
UNREADABLE = {
    "status": "error",
    "message": (
        "Nothing was refunded or passed on: the amount can't be read. Call the tool again "
        'with digits and a point only, such as "2299.00".'
    ),
}


# [start:refund-amount]
def refund_amount(tool_name: str, args: dict, tool_context: ToolContext) -> Decimal | None:
    """The amount a refund tool is about to pay, or None if we cannot tell."""
    try:
        if tool_name == "refund_partial_return":  # no amount argument: work it out
            quote = quote_partial_return(
                args.get("order_id"),
                args.get("sku"),
                args.get("quantity"),
                args.get("damaged"),
                tool_context,
            )
            # No quote (say, the wrong item, or a quantity of "lots"): the tool refuses too.
            return Decimal(quote["refund"]) if quote["status"] == "quoted" else Decimal(0)
        amount = to_cents(Decimal(str(args.get("amount"))))
        return amount if amount.is_finite() else None  # "NaN" and "Infinity" are Decimals too
    except (InvalidOperation, ValueError, TypeError, AttributeError):
        return None


# [end:refund-amount]


def returned_item(args: dict) -> dict:
    """What a partial return gives back, as the tool itself writes it down."""
    item = {k: args.get(k) for k in ("sku", "quantity", "damaged")}
    return {**item, "sku": str(item["sku"]).strip().upper()}


def paid_before(tool_name: str, args: dict, amount: Any, ctx: ToolContext) -> dict | None:
    """The refund, if this very request has been paid already (Chapter 13)."""
    item = returned_item(args) if tool_name == "refund_partial_return" else {}
    return already_paid(str(args.get("order_id")).strip().upper(), Decimal(amount), item, ctx)


# [start:check-before-asking]
async def check_before_asking(
    tool: BaseTool,
    args: dict,
    tool_context: ToolContext,
) -> dict | None:
    """Before the guard: never ask a supervisor to approve what the tool would refuse."""
    order_id, reason = args.get("order_id"), args.get("reason")
    if tool.name not in REFUND_TOOLS:
        return None
    order = orders.get_order_for(tool_context.user_id, order_id)
    if order is None:
        return None  # not this customer's order: the tool refuses it
    amount = refund_amount(tool.name, args, tool_context)
    if amount is None:
        return dict(UNREADABLE)
    if amount <= 0:
        return None  # nothing to pay: the tool says why
    if payments.refunded_so_far(str(order_id)) + amount <= REFUND_LIMIT:
        return None  # no supervisor needed: the tool makes the same checks itself
    if paid_before(tool.name, args, amount, tool_context):
        return None  # already paid: the guard says so
    if tool.name == "issue_refund":
        return await issue_problem(order_id, reason, tool_context)
    if problem := returned_already(order, returned_item(args)):
        return problem
    return await return_problem(args.get("damaged"), reason, tool_context)


# [end:check-before-asking]


# [start:refund-guard]
def refund_limit_guard(
    tool: BaseTool,
    args: dict,
    tool_context: ToolContext,
) -> dict | None:
    """Before every tool call: stop a refund that goes over the limit."""
    if tool.name not in REFUND_TOOLS:
        return None  # not a refund: let the call go ahead
    order = orders.get_order_for(tool_context.user_id, args.get("order_id"))
    if order is None:
        return None  # not this customer's order: the tool refuses it
    amount = refund_amount(tool.name, args, tool_context)
    # A run that was cut off after paying, and resumed: don't count that refund twice.
    if amount is not None and (paid := paid_before(tool.name, args, amount, tool_context)):
        return {"status": "refunded", **payments.receipt(paid)}
    # Small refunds add up, so count what this order has already had.
    earlier = payments.refunded_so_far(str(args.get("order_id")))
    if amount is not None and not 0 < amount <= orders.order_total(order) - earlier:
        return None  # nothing to pay, or more than is left: the tool refuses it
    if amount is None or earlier + amount > REFUND_LIMIT:  # fail closed
        order_id = str(args.get("order_id")).strip().upper()
        stopped = [order_id, str(amount)]
        if tool_context.state.get("temp:stopped_refund", stopped) != stopped:  # Chapter 14
            return {
                "status": "blocked",
                "message": (
                    "Another refund from this message is already going to a supervisor. This one "
                    "was NOT passed on: ask the customer to send it in a separate message."
                ),
            }
        tool_context.state["temp:stopped_refund"] = stopped
        so_far = {"already_refunded": str(earlier)} if earlier else {}
        tool_context.state["pending_refund"] = {
            "tool": tool.name,
            "args": dict(args),
            "order_id": order_id,
            "amount": str(args.get("amount")) if amount is None else f"{amount:.2f}",
            **so_far,
        }
        return {
            "status": "blocked",
            "message": (
                f"Refunds above ${REFUND_LIMIT} need a supervisor's approval. "
                "Tell the customer the request has been passed to the team; "
                "do not say it is refunded."
            ),
        }
    return None


# [end:refund-guard]


# [start:mask-cards]
CARD = re.compile(
    r"(?<!\d)(?!(?<=[Ww][Hh]-)\d{5}\b)"  # not an order number
    r"(?:\d[\s\u2013-]{0,3}){9,15}(\d{4})(?!\d)"  # 13 to 19 digits
)


def mask_cards(value):
    """The same data, with the card numbers masked in every piece of text."""
    if isinstance(value, str):
        return CARD.sub(r"[card ending \1]", value)
    if isinstance(value, dict):
        return {key: mask_cards(item) for key, item in value.items()}
    if isinstance(value, list):
        return [mask_cards(item) for item in value]
    if hasattr(value, "model_dump"):  # the memory service's own records
        return mask_cards(value.model_dump(mode="json"))
    return value


def mask_card_numbers(
    callback_context: CallbackContext,
    llm_request: LlmRequest,
) -> None:
    """Before every model call: replace anything that looks like a card number."""
    for content in llm_request.contents or []:
        for part in content.parts or []:
            if part.text:
                part.text = CARD.sub(r"[card ending \1]", part.text)
            result = part.function_response
            if result and result.name == "load_memory":  # old messages, as the customer typed them
                result.response = mask_cards(result.response)
    return None  # carry on with the (edited) request


# [end:mask-cards]


# [start:memory-unavailable]
def memory_unavailable(
    tool: BaseTool,
    args: dict,
    tool_context: ToolContext,
    error: Exception,
) -> dict | None:
    """When a tool fails: if it was the memory search, let the agent answer without it."""
    if tool.name != "load_memory":
        return None  # any other failure stops the run, as before
    return {"status": "error", "message": "Past conversations can't be searched right now."}


# [end:memory-unavailable]


# [start:calculator-check]
NO_CALCULATION = {
    "status": "error",
    "message": (
        "The calculator gave no answer. Do not work it out yourself: tell the "
        "customer you can't give that total right now."
    ),
}


def calculator_failed(
    tool: BaseTool,
    args: dict,
    tool_context: ToolContext,
    error: Exception,
) -> dict | None:
    """When a tool fails: if it was the calculator, let the agent carry on."""
    return dict(NO_CALCULATION) if tool.name == "calculator" else None


def calculator_must_answer(
    tool: BaseTool,
    args: dict,
    tool_context: ToolContext,
    tool_response: Any,
) -> dict | None:
    """After a tool: an empty reply from the calculator is not an answer."""
    if tool.name == "calculator" and not re.search(r"\d", str(tool_response)):
        return dict(NO_CALCULATION)  # it holds no number
    return None


# [end:calculator-check]


# [start:model-unavailable]
SORRY = "I'm sorry, our assistant isn't available right now."


def model_unavailable(
    callback_context: CallbackContext,
    llm_request: LlmRequest,
    error: Exception,
) -> LlmResponse:
    """When a model fails, after retries and any backup: answer for it."""
    agent, run = callback_context.agent_name, callback_context.invocation_id
    log.error("%s: the model failed: %r", agent, error)
    if agent == "classifier":
        return _say('{"category": "general"}')  # the general agent answers
    return _say(sorry(callback_context.session.events, run))


def sorry(events: list, run: str) -> str:
    """An apology that names what the tools had already done in this run."""
    results = [
        r.response or {}
        for event in events
        if event.invocation_id == run
        for r in event.get_function_responses()
    ]
    paid = [
        f"Your refund of {dollars(r['amount'])} ({r['refund_id']}) is issued."
        for r in results
        if r.get("status") == "refunded"
    ]
    done = list(dict.fromkeys(paid))  # asked for twice, but paid once
    if any(r.get("status") == "blocked" for r in results):
        done.append("Your refund request has been passed to our team.")
    if done:
        done.append("There's no need to ask again.")
    else:
        done.append("Please try again in a few minutes.")
    return " ".join([SORRY, *done])


def _say(text: str) -> LlmResponse:
    """A model's reply with this text."""
    part = types.Part(text=text)
    return LlmResponse(content=types.Content(role="model", parts=[part]))


# [end:model-unavailable]


# [start:log-usage]
def count_model_calls(
    callback_context: CallbackContext, llm_response: LlmResponse
) -> LlmResponse | None:
    """After every model call: count calls in this session, for cost tracking."""
    if llm_response.partial:
        return None  # a piece of a streamed response, not a new call
    state = callback_context.state
    # "or 0": undoing a message (Chapter 7) can leave the count as None.
    state["model_calls"] = (state.get("model_calls") or 0) + 1
    return None  # keep the model's response as it is


# [end:log-usage]
