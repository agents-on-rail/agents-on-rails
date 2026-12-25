"""Tools: functions the model may ask Wendlow Home's code to run (Chapter 3)."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from pathlib import Path

from google.adk.tools.tool_context import ToolContext

from services import customers, faq, orders, payments

from .policy import REFUND_LIMIT, RESTOCKING_FEE_RATE, to_cents

POLICY_FILE = Path(__file__).parent.parent / "services" / "policy.md"


# [start:search-faq]
def search_faq(question: str) -> dict:
    """Search Wendlow Home's FAQ for answers to a customer's general question.

    Use this for questions about delivery, returns, refund timing, product care
    and the Wendlow app. Do not use it to look up a specific order.

    Args:
        question: The customer's question, in their own words.

    Returns:
        A dict with "status" ("found" or "not_found") and, when found,
        "answers": the closest {"q", "a"} pairs. They may not fit: if none
        answers the question, say so and offer to pass it to the team.
    """
    answers = faq.search(question)
    if not answers:
        return {
            "status": "not_found",
            "message": "No FAQ entry matches. Do not guess: offer to pass it to the team.",
        }
    return {"status": "found", "answers": answers}


# [end:search-faq]


# [start:lookup-order]
def lookup_order(order_id: str, tool_context: ToolContext) -> dict:
    """Look up one of the customer's orders by its order number.

    Use this whenever a customer mentions an order number or asks about
    something they bought.

    Args:
        order_id: "WH-" and five digits, for example "WH-12345". If the
            customer leaves out the "WH-", add it.

    Returns:
        A dict with "status" ("found" or "not_found") and, when found, the
        order: items, prices in US dollars, delivery date and status. "paid"
        is the total after any discount.
    """
    order = orders.get_order(order_id)
    account = customers.get_account(tool_context.user_id)
    # Data is read as the customer would see it: someone else's order is "not found".
    if order is None or account is None or order["customer"] != account["name"]:
        return {
            "status": "not_found",
            "message": f"No order {order_id} on this customer's account. Ask them to check it.",
        }
    return {
        "status": "found",
        "order": order,
        "paid": str(orders.order_total(order)),
        "guidance": "If the customer reports damage, ask for a photo before discussing a refund.",
    }


# [end:lookup-order]


def get_refund_policy() -> dict:
    """Return Wendlow Home's written refund policy.

    Use this before answering any question about refunds, returns or fees.
    Quote the policy; do not paraphrase amounts or time limits from memory.

    Returns:
        A dict with "status" and "policy", the full policy text.
    """
    return {"status": "found", "policy": POLICY_FILE.read_text(encoding="utf-8")}


# [start:photo-check]
PHOTO_TYPES = {"image/jpeg", "image/png", "image/webp", "image/heic"}
DAMAGE_WORDS = ("damage", "broke", "crack", "shatter", "smash", "chipped", "faulty", "defect")

OVER_LIMIT = {
    "status": "error",
    "message": (
        "Not refunded: another refund on this order was paid at the same moment, and together "
        "they are above the limit. Call the tool again for this refund, on its own."
    ),
}


def _reports_damage(reason: str, tool_context: ToolContext) -> bool:
    """True if the model's reason, or anything the customer wrote here, mentions damage."""
    said = [reason]
    for event in tool_context.session.events:
        if event.author == "user" and event.content:
            said += [part.text for part in event.content.parts or [] if part.text]
    return any(word in text.lower() for text in said for word in DAMAGE_WORDS)


async def _has_photo(tool_context: ToolContext) -> bool:
    """True if any file the customer uploaded in this session is a photo."""
    for name in await tool_context.list_artifacts():
        part = await tool_context.load_artifact(name)
        if part and part.inline_data and part.inline_data.mime_type in PHOTO_TYPES:
            return True
    return False


# [end:photo-check]


# [start:issue-refund]
async def issue_refund(order_id: str, amount: str, reason: str, tool_context: ToolContext) -> dict:
    """Issue a refund to the customer's original payment method.

    Use this only after you have looked up the order and checked the refund
    policy, and the refund is allowed by it. For damaged items, the customer
    must have uploaded a photo of the damage first.

    Args:
        order_id: The order number, for example "WH-12345".
        amount: The amount in US dollars, as a string such as "59.99".
        reason: A short reason, for example "damaged on arrival".

    Returns:
        A dict with "status" ("refunded", "needs_photo" or "error") and details.
    """
    order = orders.get_order(order_id)
    account = customers.get_account(tool_context.user_id)
    if order is None or account is None or order["customer"] != account["name"]:
        return {"status": "error", "message": f"No order {order_id} on this customer's account."}
    if _reports_damage(reason, tool_context) and not await _has_photo(tool_context):
        return {
            "status": "needs_photo",
            "message": "Damaged items need a photo. Ask the customer to upload one.",
        }
    # From here to the payment nothing waits, so no other refund can come in between.
    try:
        value = Decimal(amount).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        return {"status": "error", "message": f"'{amount}' is not an amount."}
    # The same request in the same run is one refund, however often the tool runs.
    request_id = f"{tool_context.invocation_id}:{order['order_id']}:{value}"
    if earlier := payments.find_refund(request_id):
        return {"status": "refunded", **payments.receipt(earlier)}
    so_far = payments.refunded_so_far(order["order_id"])
    left = orders.order_total(order) - so_far
    if not value.is_finite() or not 0 < value <= left:  # "NaN" is a Decimal too
        return {
            "status": "error",
            "message": f"The amount must be above $0 and at most ${left}, what is left to refund.",
        }
    if so_far + value > REFUND_LIMIT:  # the guard ran before the wait for the photo: look again
        return dict(OVER_LIMIT)
    refund = payments.send_refund(order["order_id"], value, reason, request_id)
    return {"status": "refunded", **payments.receipt(refund)}


# [end:issue-refund]


# [start:quote]
def quote_partial_return(
    order_id: str, sku: str, quantity: int, damaged: bool, tool_context: ToolContext
) -> dict:
    """Work out exactly what a customer gets back for returning some items of an order.

    Use this before offering a refund for part of an order. Never calculate
    refund amounts yourself.

    Args:
        order_id: The order number, for example "WH-10399".
        sku: The item's code from lookup_order, for example "PEBBLE-MUG".
        quantity: How many of that item are being returned.
        damaged: True if the items arrived damaged (no restocking fee).

    Returns:
        A dict with "status" and, when "quoted", the exact breakdown in US dollars.
    """
    order = orders.get_order(order_id)
    account = customers.get_account(tool_context.user_id)
    if order is None or account is None or order["customer"] != account["name"]:
        return {"status": "error", "message": f"No order {order_id} on this customer's account."}
    item = next((i for i in order["items"] if i["sku"] == sku), None)
    if item is None or not 0 < quantity <= item["qty"]:
        return {"status": "error", "message": "That item or quantity is not on the order."}
    discount = Decimal(order["order_discount_rate"])
    unit_paid = to_cents(Decimal(item["price"]) * (1 - discount))  # discount spread evenly
    goods = to_cents(unit_paid * quantity)
    fee = Decimal("0.00") if damaged else to_cents(goods * RESTOCKING_FEE_RATE)
    return {
        "status": "quoted",
        "unit_price_paid": str(unit_paid),
        "goods": str(goods),
        "restocking_fee": str(fee),
        "refund": str(goods - fee),
    }


# [end:quote]
