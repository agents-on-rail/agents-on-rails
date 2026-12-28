"""Tools: functions the model may ask Wendlow Home's code to run (Chapter 3)."""

from __future__ import annotations

import asyncio
import logging
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path

from google.adk.tools.tool_context import ToolContext

import services
from services import faq, orders, payments

from .archive import WAIT_SECONDS
from .policy import REFUND_LIMIT, RESTOCKING_FEE_RATE, RETURN_WINDOW_DAYS, to_cents
from .uploads import photo_type

# Found through the services package, not this file: on Cloud Run the agent sits in
# /app/agents/ and --extra_packages puts services in /app/ (Chapter 17).
log = logging.getLogger(__name__)
POLICY_FILE = Path(services.__file__).parent / "policy.md"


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
        is the total after any discount. "refunds" lists the refunds already
        issued on this order: if the customer asks for one of them again, tell
        them it is issued, with its ID, and do not refund it a second time.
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
        "refunds": payments.refunds_on(order["order_id"]),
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


NOT_OUR_MISTAKE = (  # "nothing is missing", "not the wrong item", "I ordered the wrong item"
    r"\b(?:no|not|nothing|\w+n't|ordered|bought|chose|picked)(?: (?:is|was|are|the|a))* "
    rf"(?:{'|'.join(OUR_MISTAKES)})"
)


def _our_mistake(reason: str) -> bool:
    """True if the reason names a mistake of ours, and not that there was none."""
    text = re.sub(NOT_OUR_MISTAKE, "", reason.lower().replace("\u2019", "'"))
    # From the start of a word: "missing", but not "dismissing".
    return bool(re.search(rf"\b(?:{'|'.join(OUR_MISTAKES)})", text))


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


# [start:return-window]
def _outside_window(order: dict) -> dict | None:
    """The return window, in code (Chapter 20). Before, it was only text."""
    days = order.get("delivered_days_ago")
    if days is not None and 0 <= days <= RETURN_WINDOW_DAYS:
        return None
    return {
        "status": "outside_window",
        "message": (
            f"Not delivered in the last {RETURN_WINDOW_DAYS} days, so you can't "
            "refund it. If it's faulty or we made a mistake, don't say it's too "
            "late: the customer may still have rights. Offer to pass the request "
            "to the support team."
        ),
    }


# [end:return-window]


# [start:order-problem]
def _order_problem(order_id: str, tool_context: ToolContext) -> dict | None:
    """Why this order cannot be refunded to this customer at all, or None if it can."""
    order = orders.get_order_for(tool_context.user_id, order_id)
    if order is None:
        return {"status": "error", "message": f"No order {order_id} on this customer's account."}
    late = _outside_window(order)  # Chapter 20: a limit on what the bot does by itself
    if late and tool_context.state.get("temp:approved_total"):
        return None  # a supervisor approved it: the day they answered doesn't matter
    return late


# [end:order-problem]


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
    must have uploaded a photo of the damage first. For a change of mind, use
    refund_partial_return instead, even for a whole order: it takes off the fee.

    Args:
        order_id: The order number, for example "WH-12345".
        amount: The amount in US dollars, as a string such as "59.99".
        reason: A short reason: "damaged on arrival", "wrong item" or
            "missing item".

    Returns:
        A dict with "status" ("refunded", "needs_photo", "outside_window" or
        "error") and details.
    """
    if problem := await issue_problem(order_id, reason, tool_context):
        return problem
    return _pay(order_id, amount, reason, tool_context)


# [end:issue-refund]


async def issue_problem(order_id: str, reason: str, tool_context: ToolContext) -> dict | None:
    """What issue_refund checks before the amount: why it can't be refunded, or None."""
    if problem := _order_problem(order_id, tool_context):
        return problem
    reason = str(reason or "")  # the model may send none
    if not (_mentions_damage(reason) or _our_mistake(reason)):
        return {
            "status": "error",
            "message": (
                "Only damage, or a mistake of ours, is refunded without the restocking "
                "fee. For a change of mind, use refund_partial_return."
            ),
        }
    if _needs_photo(reason, tool_context):
        return await _photo_problem(tool_context)
    return None


# [start:already-paid]
def request_key(run_id: str, order_id: str, value: Decimal, item: dict) -> str:
    """What makes two calls the same refund: the run, the order, and what is refunded."""
    return f"{run_id}:{order_id}:{item or value}"


def already_paid(
    order_id: str, value: Decimal, item: dict, tool_context: ToolContext
) -> dict | None:
    """The refund that has already paid for this request, or None.

    In this run, it's the same request again. In an earlier run of the conversation, it's a
    payment nobody was told about: that run stopped before the tool's result was saved.
    """
    events = tool_context.session.events
    told = {refund_id for event in events for refund_id in _refunds_told(event)}
    for run_id in dict.fromkeys([tool_context.invocation_id, *(e.invocation_id for e in events)]):
        refund = payments.find_refund(request_key(run_id, order_id, value, item))
        if refund and (run_id == tool_context.invocation_id or refund["refund_id"] not in told):
            return refund
    return None


def _refunds_told(event) -> list[str]:
    """The IDs of refunds whose result was saved in this event."""
    results = [r.response for r in event.get_function_responses()]
    decision = event.actions.state_delta.get("last_refund_decision")  # Chapter 14
    results.append((decision or {}).get("outcome"))
    return [r["refund_id"] for r in results if isinstance(r, dict) and r.get("refund_id")]


# [end:already-paid]


def returned_already(order: dict, item: dict) -> dict | None:
    """Nobody can return more of an item than they bought."""
    bought = next(i["qty"] for i in order["items"] if i["sku"] == item["sku"])
    returned = payments.returned_so_far(order["order_id"], item["sku"])
    if returned + item["quantity"] <= bought:
        return None
    return {"status": "error", "message": f"Already refunded: {returned} of the {bought} bought."}


# [start:pay]
def _pay(order_id: str, amount: str, reason: str, tool_context: ToolContext, **item) -> dict:
    """Every refund ends here: the checks on the order and the amount, then the payment.

    Nothing in it waits (no "await"), so no other refund can come between check and payment.
    """
    if problem := _order_problem(order_id, tool_context):
        return problem
    order = orders.get_order(order_id)
    try:
        value = to_cents(Decimal(amount))  # rounded as the guard rounds it
    except (InvalidOperation, ValueError, TypeError):
        return {"status": "error", "message": f"'{amount}' is not an amount."}
    # The same request is one refund, however often the tool runs.
    request_id = request_key(tool_context.invocation_id, order["order_id"], value, item)
    if earlier := already_paid(order["order_id"], value, item, tool_context):
        return {"status": "refunded", **payments.receipt(earlier)}
    if item and (problem := returned_already(order, item)):  # a partial return
        return problem
    so_far = payments.refunded_so_far(order["order_id"])
    left = orders.order_total(order) - so_far
    if not value.is_finite() or not 0 < value <= left:  # "NaN" is a Decimal too
        return {
            "status": "error",
            "message": f"The amount must be above $0 and at most ${left}, what is left to refund.",
        }
    # An approval (Chapter 14) raises the limit to the total the supervisor was shown, no further.
    limit = max(REFUND_LIMIT, Decimal(tool_context.state.get("temp:approved_total") or 0))
    if so_far + value > limit:
        return dict(OVER_LIMIT)  # the guard ran before any wait for a photo: look again
    refund = payments.send_refund(order["order_id"], value, reason, request_id, **item)
    # One line for each refund, to count and to alert on: no names, no customer's words.
    log.info("refund: paid %s, delivered %s days ago", value, order["delivered_days_ago"])
    return {"status": "refunded", **payments.receipt(refund)}


# [end:pay]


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
    if problem := _order_problem(order_id, tool_context):
        return problem
    order = orders.get_order(order_id)
    if order["status"] != "delivered":
        return {"status": "error", "message": "Not delivered yet, so it can't be returned."}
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


# [start:partial-refund]
async def refund_partial_return(
    order_id: str, sku: str, quantity: int, damaged: bool, reason: str, tool_context: ToolContext
) -> dict:
    """Refund some items of an order: quote the exact amount, then issue that refund.

    Use this when the customer has confirmed which items, and how many, they are
    returning. The amount is worked out for you; never pass one.

    Args:
        order_id: The order number, for example "WH-10399".
        sku: The item's code from lookup_order, for example "PEBBLE-MUG".
        quantity: How many of that item are being returned.
        damaged: True if the items arrived damaged (no restocking fee).
        reason: A short reason, for example "changed mind".

    Returns:
        A dict with "status" and details, as from issue_refund, plus the quote.
    """
    quote = quote_partial_return(order_id, sku, quantity, damaged, tool_context)
    if quote["status"] != "quoted":
        return quote
    if problem := await return_problem(damaged, reason, tool_context):
        return problem
    item = {"sku": _tidy(sku), "quantity": quantity, "damaged": damaged}
    result = _pay(order_id, quote["refund"], reason, tool_context, **item)
    return {**result, "quote": quote}


# [end:partial-refund]


async def return_problem(damaged: bool, reason: str, tool_context: ToolContext) -> dict | None:
    """What refund_partial_return checks after the quote: why it can't be refunded, or None."""
    if reason is None:  # the model left it out
        return {"status": "error", "message": 'Give a short reason, such as "changed mind".'}
    if not damaged and _mentions_damage(reason):
        return {"status": "error", "message": "The reason says damaged: set damaged to True."}
    if damaged or _reports_damage(reason, tool_context):  # the model's word, or the customer's
        return await _photo_problem(tool_context)
    return None


def waiting_refunds(state) -> dict[str, dict]:
    """The refunds a supervisor has been asked about, by their key in state."""
    start, items = "refund_waiting:", state.to_dict().items()
    return {k: v for k, v in items if v and k.startswith(start)}


# [start:cancel-refund]
def cancel_refund_request(order_id: str, tool_context: ToolContext) -> dict:
    """Cancel the customer's refund requests that are waiting for a supervisor.

    Use this when the customer no longer wants a refund that was passed to the
    team, for example because they are keeping the item.

    Args:
        order_id: The order number, for example "WH-12345".

    Returns:
        A dict with "status" ("canceled" or "error") and details.
    """
    state, order_id = tool_context.state, _tidy(order_id)
    waiting = waiting_refunds(state)
    mine = {k: v for k, v in waiting.items() if v["order_id"] == order_id}
    if not mine:
        return {
            "status": "error",
            "message": f"No refund on {order_id} is waiting: nothing to cancel.",
        }
    for key in mine:
        state[key] = None  # settle_refund pays nothing without it
    amounts = [v["amount"] for v in mine.values()]
    return {"status": "canceled", "amounts": amounts}


# [end:cancel-refund]
