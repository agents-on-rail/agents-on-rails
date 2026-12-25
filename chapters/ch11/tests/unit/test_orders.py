"""Order totals to the cent, and order numbers with small letters or spaces."""

from decimal import Decimal

from services.orders import get_order, order_total


def test_the_total_is_the_sum_of_the_prices_paid():
    glasses = {"items": [{"price": "19.95", "qty": 2}], "order_discount_rate": "0.10"}
    assert order_total(glasses) == Decimal("35.92")  # two at $17.96
    assert order_total(get_order("WH-10399")) == Decimal("67.50")


def test_small_letters_spaces_and_wrong_types_are_safe():
    assert get_order(" wh-10417 ")["order_id"] == "WH-10417"
    assert get_order(10417) is None and get_order(None) is None


def test_changing_a_looked_up_order_does_not_change_the_real_one():
    get_order("WH-10399")["items"][0]["price"] = "0.01"
    assert get_order("WH-10399")["items"][0]["price"] == "15.00"
