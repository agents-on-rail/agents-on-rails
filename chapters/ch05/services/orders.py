"""The order service: orders, items, prices and delivery dates.

Dates are relative to "today" so the story never goes out of date (story bible, section 6).
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal


def _days_ago(n: int) -> str:
    return (date.today() - timedelta(days=n)).isoformat()


# [start:orders]
ORDERS: dict[str, dict] = {
    "WH-10417": {
        "customer": "Olivia Bennett",
        "region": "UK",
        "items": [{"sku": "HARLOW-BLENDER", "name": "Harlow blender", "qty": 1, "price": "59.99"}],
        "order_discount_rate": "0",
        "delivered_days_ago": 6,
        "status": "delivered",
    },
    "WH-10388": {
        "customer": "Ethan Brooks",
        "region": "US",
        "items": [
            {"sku": "SMART-KETTLE", "name": "Wendlow smart kettle", "qty": 1, "price": "89.00"}
        ],
        "order_discount_rate": "0",
        "delivered_days_ago": 20,
        "status": "delivered",
    },
    "WH-10452": {
        "customer": "Sofía Martín",
        "region": "ES",
        "items": [
            {"sku": "CALDER-SOFA-3", "name": "Calder three-seat sofa", "qty": 1, "price": "2299.00"}
        ],
        "order_discount_rate": "0",
        "delivered_days_ago": 3,
        "status": "delivered",
    },
    "WH-10399": {
        "customer": "Ananya Iyer",
        "region": "IN",
        "items": [
            {"sku": "PEBBLE-MUG", "name": "Pebble stoneware mug", "qty": 5, "price": "15.00"}
        ],
        "order_discount_rate": "0.10",
        "delivered_days_ago": 12,
        "status": "delivered",
    },
}
# [end:orders]


def get_order(order_id: str) -> dict | None:
    """Return a copy of the order with its delivery date, or None if it does not exist."""
    order = ORDERS.get(order_id.strip().upper())
    if order is None:
        return None
    result = {"order_id": order_id.strip().upper(), **order}
    result["delivered_on"] = _days_ago(order["delivered_days_ago"])
    return result


def order_total(order: dict) -> Decimal:
    """What the customer actually paid, after any order-level discount."""
    gross = sum(Decimal(i["price"]) * i["qty"] for i in order["items"])
    rate = Decimal(order["order_discount_rate"])
    return (gross * (1 - rate)).quantize(Decimal("0.01"))
