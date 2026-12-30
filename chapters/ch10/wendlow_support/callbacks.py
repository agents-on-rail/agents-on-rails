"""Callbacks: checkpoints that run at fixed points, whatever the model decides (Chapter 6)."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Any

from google.adk.agents.callback_context import CallbackContext
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.tools.base_tool import BaseTool
from google.adk.tools.tool_context import ToolContext

from services import orders, payments

from .policy import REFUND_LIMIT, to_cents


# [start:refund-guard]
def refund_limit_guard(
    tool: BaseTool,
    args: dict,
    tool_context: ToolContext,
) -> dict | None:
    """Before every tool call: stop a refund that goes over the limit."""
    if tool.name != "issue_refund":
        return None  # not a refund: let the call go ahead
    if orders.get_order_for(tool_context.user_id, args.get("order_id")) is None:
        return None  # not this customer's order: the tool refuses it
    try:
        amount = to_cents(Decimal(str(args.get("amount"))))
        amount = amount if amount.is_finite() else None  # "NaN" is a Decimal too
    except (InvalidOperation, ValueError):
        amount = None
    # Small refunds add up, so count what this order has already had.
    earlier = payments.refunded_so_far(str(args.get("order_id")))
    if amount is None or earlier + amount > REFUND_LIMIT:  # fail closed
        so_far = {"already_refunded": str(earlier)} if earlier else {}
        tool_context.state["pending_refund"] = {
            "order_id": args.get("order_id"),
            "amount": str(args.get("amount")),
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
