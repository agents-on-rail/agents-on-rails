"""The payments service: records refunds (faked; no money ever moves)."""

from __future__ import annotations

from decimal import Decimal

REFUNDS: list[dict] = []


def refunded_so_far(order_id: str) -> Decimal:
    """Everything already refunded on an order."""
    order_id = order_id.strip().upper()
    return sum((Decimal(r["amount"]) for r in REFUNDS if r["order_id"] == order_id), Decimal(0))


def returned_so_far(order_id: str, sku: str) -> int:
    """How many of one item have already been refunded on an order."""
    return sum(r["quantity"] for r in REFUNDS if (r["order_id"], r.get("sku")) == (order_id, sku))


def find_refund(request_id: str) -> dict | None:
    """The refund a request has already been paid with, or None."""
    return next((r for r in REFUNDS if r["request_id"] == request_id), None)


def receipt(refund: dict) -> dict:
    """What the bot may see of a refund: everything but the internal request ID."""
    return {k: v for k, v in refund.items() if k != "request_id"}


def refunds_on(order_id: str) -> list[dict]:
    """The refunds already issued on an order, as the bot may see them."""
    return [receipt(r) for r in REFUNDS if r["order_id"] == order_id]


def send_refund(order_id: str, amount: Decimal, reason: str, request_id: str, **item) -> dict:
    """Record a refund and return it with its ID (R-0001, ...).

    request_id is the idempotency key: the same request sent twice is paid once,
    and a new request is a new refund, even for the same order and amount.
    item says what is being returned (sku, quantity, damaged), for a partial return.
    """
    if earlier := find_refund(request_id):
        return earlier
    refund = {
        "refund_id": f"R-{len(REFUNDS) + 1:04d}",
        "order_id": order_id,
        "amount": str(amount),
        "reason": reason,
        "request_id": request_id,
        **item,
    }
    REFUNDS.append(refund)
    return refund
