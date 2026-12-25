"""The code's numbers must match the ones in the book exactly."""

from decimal import Decimal

from wendlow_support.policy import REFUND_LIMIT, RESTOCKING_FEE_RATE, RETURN_WINDOW_DAYS, to_cents


def test_policy_constants():
    assert REFUND_LIMIT == Decimal("500.00")
    assert RESTOCKING_FEE_RATE == Decimal("0.05")
    assert RETURN_WINDOW_DAYS == 30


def test_ananyas_mugs():
    """Five mugs at $15 with 10% off the order; two returned on a change of mind."""
    paid = to_cents(5 * Decimal("15.00") * Decimal("0.90"))
    per_mug = to_cents(paid / 5)
    goods = to_cents(2 * per_mug)
    fee = to_cents(goods * RESTOCKING_FEE_RATE)
    assert (paid, per_mug, goods, fee, goods - fee) == (
        Decimal("67.50"),
        Decimal("13.50"),
        Decimal("27.00"),
        Decimal("1.35"),
        Decimal("25.65"),
    )


def test_large_refunds_need_a_person():
    assert Decimal("59.99") <= REFUND_LIMIT  # Olivia's blender: the bot may refund
    assert Decimal("2299.00") > REFUND_LIMIT  # Sofía's sofa: a supervisor must approve
