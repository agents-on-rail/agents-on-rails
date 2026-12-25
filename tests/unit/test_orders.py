"""Order totals to the cent, and order numbers in any form."""

from decimal import Decimal

from services.orders import get_order, order_total


def test_the_total_is_the_sum_of_the_prices_paid():
    glasses = {"items": [{"price": "19.95", "qty": 2}], "order_discount_rate": "0.10"}
    assert order_total(glasses) == Decimal("35.92")  # two at $17.96
    assert order_total(get_order("WH-10399")) == Decimal("67.50")


def test_an_order_number_in_any_form_is_looked_up_safely():
    assert get_order(" wh-10417 ")["order_id"] == "WH-10417"
    assert get_order(10417) is None and get_order(None) is None
