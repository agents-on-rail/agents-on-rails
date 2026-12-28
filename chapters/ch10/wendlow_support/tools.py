"""Tools: functions the model may ask Wendlow Home's code to run (Chapter 3)."""

from __future__ import annotations

import asyncio
import logging
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path

from google.adk.tools.tool_context import ToolContext

from services import faq, orders, payments

from .archive import WAIT_SECONDS
from .policy import REFUND_LIMIT, RESTOCKING_FEE_RATE, to_cents
from .uploads import photo_type

log = logging.getLogger(__name__)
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
    # Read as the customer would see it: someone else's order is "not found".
    order = orders.get_order_for(tool_context.user_id, order_id)
    if order is None:
        return {
            "status": "not_found",
            "message": f"No order {order_id} on this account. Ask them to check.",
        }
    return {
        "status": "found",
        "order": order,
        "paid": str(orders.order_total(order)),
        "guidance": "For damage, ask for a photo before discussing a refund.",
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


DAMAGE_WORDS = (
    "damage", "broke", "crack", "shatter", "smash", "chipped", "faulty", "defect", "dent",
    "scratch", "split", "torn", "leak", "in pieces", "stopped working", "doesn't work",
)  # fmt: skip
DAMAGE = rf"\b(?:{'|'.join(DAMAGE_WORDS)})\w*"
NOT_DAMAGE = (  # "nothing is broken", "not damaged or scratched"
    r"\b(?:no|not|never|nothing|without|\w+n't)(?: (?:is|was|are|been|arrived|any))* "
    rf"{DAMAGE}(?: (?:or|nor) {DAMAGE})*"
)


def _mentions_damage(text: str) -> bool:
    """True if the text says that something is damaged, and not that nothing is."""
    text = text.lower().replace("\u2019", "'")  # a phone types a curly apostrophe
    return bool(re.search(DAMAGE, re.sub(NOT_DAMAGE, "", text)))


# [start:photo-rule]
UPLOADED = re.compile(r'\[Uploaded Artifact: "[^"\n]*"\]')
OUR_MISTAKES = (
    "wrong item", "wrong color", "wrong colour", "missing", "never arrived",
)  # fmt: skip
CHANGE_OF_MIND = (
    "mind", "unwanted", "no longer", "not want", "n't want", "not need", "n't need",
)  # fmt: skip


def _reports_damage(reason: str, tool_context: ToolContext) -> bool:
    """True if the reason, or anything the customer wrote, mentions damage."""
    said = []
    for event in tool_context.session.events:
        if event.author == "user" and event.content:
            said += [part.text for part in event.content.parts or [] if part.text]
    # The plugin's note for a file isn't the customer's words, but its name.
    said = [text for text in said if not UPLOADED.fullmatch(text)]
    return any(_mentions_damage(text) for text in [reason, *said])


def _needs_photo(reason: str, tool_context: ToolContext) -> bool:
    """True unless the reason never needs a photo, and nobody mentions damage."""
    no_photo = OUR_MISTAKES + CHANGE_OF_MIND
    if not any(words in reason.lower() for words in no_photo):
        return True
    return _reports_damage(reason, tool_context)


# [end:photo-rule]


NEEDS_PHOTO = {
    "status": "needs_photo",
    "message": (
        "Damaged items need a photo, and none of the files here is one (JPEG, PNG, WebP or "
        "HEIC). Tell the customer, ask for a photo, and don't call this again before it arrives."
    ),
}
NO_STORAGE = {
    "status": "error",
    "message": "Not refunded: uploaded files can't be opened right now. Offer to pass it on.",
}
OVER_LIMIT = {
    "status": "error",
    "message": (
        "Not refunded: another refund on this order was paid at the same moment, and together "
        "they are above the limit. Call the tool again for this refund, on its own."
    ),
}


# [start:photo-check]
async def _has_photo(tool_context: ToolContext) -> bool:
    """True if any file the customer uploaded in this session is a photo."""
    for name in await tool_context.list_artifacts():
        if name.startswith("user:"):
            continue  # it belongs to all their sessions, not to this one
        part = await tool_context.load_artifact(name)
        if part and part.inline_data and photo_type(part.inline_data.data):
            return True
    return False


async def _photo_problem(tool_context: ToolContext) -> dict | None:
    """What to tell the model if there is no photo, or None if there is one."""
    try:
        found = await asyncio.wait_for(_has_photo(tool_context), WAIT_SECONDS)
    except Exception as problem:  # the storage is down: no photo, no refund
        log.warning("files can't be read: %r", problem)
        return dict(NO_STORAGE)
    return None if found else dict(NEEDS_PHOTO)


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
        reason: A short reason: "damaged on arrival", "wrong item",
            "missing item" or "change of mind".

    Returns:
        A dict with "status" ("refunded", "needs_photo" or "error") and details.
    """
    order = orders.get_order_for(tool_context.user_id, order_id)
    if order is None:
        return {"status": "error", "message": f"No order {order_id} on this customer's account."}
    if _needs_photo(reason, tool_context):
        if problem := await _photo_problem(tool_context):
            return problem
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


def _tidy(sku: str) -> str:
    """An item's code the way orders write it, however the model typed it."""
    return str(sku).strip().upper()


# [start:quote]
def quote_partial_return(
    order_id: str,
    sku: str,
    quantity: int,
    damaged: bool,
    tool_context: ToolContext,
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
    order = orders.get_order_for(tool_context.user_id, order_id)
    if order is None:
        return {"status": "error", "message": f"No order {order_id} on this customer's account."}
    item = next((i for i in order["items"] if i["sku"] == _tidy(sku)), None)
    if item is None or type(quantity) is not int or not 0 < quantity <= item["qty"]:
        return {"status": "error", "message": "That item or quantity is not on the order."}
    if type(damaged) is not bool:  # in Python, the text "false" counts as true
        return {"status": "error", "message": "damaged must be true or false."}
    discount = Decimal(order["order_discount_rate"])
    # The discount is spread evenly over the items.
    unit_paid = to_cents(Decimal(item["price"]) * (1 - discount))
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
