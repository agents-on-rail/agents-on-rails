"""Tools: functions the model may ask Wendlow Home's code to run (Chapter 3)."""

from __future__ import annotations

from pathlib import Path

from services import faq, orders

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
def lookup_order(order_id: str) -> dict:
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
    if order is None:
        return {
            "status": "not_found",
            "message": f"There is no order {order_id}. Ask the customer to check it.",
        }
    return {
        "status": "found",
        "order": order,
        "paid": str(orders.order_total(order)),
        # A just-in-time instruction: guidance that arrives with the data it is about.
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
