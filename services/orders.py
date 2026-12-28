"""The order service: orders, items, prices and delivery dates.

Dates are relative to "today" so the story never goes out of date.
"""

from __future__ import annotations

from copy import deepcopy
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal


def _days_ago(n: int) -> str:
    return (date.today() - timedelta(days=n)).isoformat()


# [start:orders]
ORDERS: dict[str, dict] = {
    "WH-10417": {
        "account": "olivia",
        "customer": "Olivia Bennett",
        "region": "UK",
        "items": [{"sku": "HARLOW-BLENDER", "name": "Harlow blender", "qty": 1, "price": "59.99"}],
        "order_discount_rate": "0",
        "delivered_days_ago": 6,
        "status": "delivered",
    },
    "WH-10388": {
        "account": "ethan",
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
        "account": "sofia",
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
        "account": "ananya",
        "customer": "Ananya Iyer",
        "region": "IN",
        "items": [
            {"sku": "PEBBLE-MUG", "name": "Pebble stoneware mug", "qty": 5, "price": "15.00"}
        ],
        "order_discount_rate": "0.10",
        "delivered_days_ago": 12,
        "status": "delivered",
    },
    "WH-10316": {  # Chapter 20: outside the return window
        "account": "ethan",
        "customer": "Ethan Brooks",
        "region": "US",
        "items": [
            {"sku": "SMART-KETTLE", "name": "Wendlow smart kettle", "qty": 1, "price": "89.00"}
        ],
        "order_discount_rate": "0",
        "delivered_days_ago": 45,
        "status": "delivered",
    },
}
# [end:orders]


def get_order(order_id: str) -> dict | None:
    """Return a copy of the order with its delivery date, or None if it does not exist."""
    order_id = str(order_id).strip().upper()
    order = ORDERS.get(order_id)
    if order is None:
        return None
    result = {"order_id": order_id, **deepcopy(order)}  # changing it must not change ours
    days = order["delivered_days_ago"]  # None if the order isn't delivered yet
    result["delivered_on"] = None if days is None else _days_ago(days)
    return result


def get_order_for(user_id: str, order_id: str) -> dict | None:
    """The order, if it belongs to this signed-in user. Otherwise None, as if it did not exist."""
    order = get_order(order_id)
    return order if order and order["account"] == user_id else None


def order_total(order: dict) -> Decimal:
    """What the customer actually paid, after any order-level discount."""
    rate = 1 - Decimal(order["order_discount_rate"])
    total = Decimal("0.00")
    for item in order["items"]:  # each unit price is rounded first, as on the receipt
        paid = (Decimal(item["price"]) * rate).quantize(Decimal("0.01"), ROUND_HALF_UP)
        total += paid * item["qty"]
    return total
