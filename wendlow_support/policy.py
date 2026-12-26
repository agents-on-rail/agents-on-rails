"""Wendlow Home's fixed numbers: the refund limit, the restocking fee and the return window.

Every figure in the book comes from here, and tests/unit/test_story_numbers.py checks them.
Money is always Decimal, never float.
"""

from decimal import ROUND_HALF_UP, Decimal

REFUND_LIMIT = Decimal("500.00")
RESTOCKING_FEE_RATE = Decimal("0.05")
RETURN_WINDOW_DAYS = 30
CENT = Decimal("0.01")


def to_cents(amount: Decimal) -> Decimal:
    """Round a money amount half-up to the cent."""
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)


def dollars(amount) -> str:
    """An amount the way people write it, such as $2,299.00 (Chapter 14)."""
    return f"${Decimal(amount):,.2f}"
