"""The payments service: records refunds (faked; no money ever moves)."""

from __future__ import annotations

from decimal import Decimal

REFUNDS: list[dict] = []


def send_refund(order_id: str, amount: Decimal, reason: str) -> dict:
    """Record a refund and return it with its ID (R-0001, ...).

    Idempotent per order and amount: asking twice returns the first refund.
    """
    for r in REFUNDS:
        if r["order_id"] == order_id and r["amount"] == str(amount):
            return r
    refund = {
        "refund_id": f"R-{len(REFUNDS) + 1:04d}",
        "order_id": order_id,
        "amount": str(amount),
        "reason": reason,
    }
    REFUNDS.append(refund)
    return refund
