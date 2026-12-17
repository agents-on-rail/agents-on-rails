"""Chapter 10 exercise: two returns, or one? Quote each, and add the refunds exactly."""

from decimal import Decimal
from types import SimpleNamespace

from wendlow_support.tools import quote_partial_return

ANANYA = SimpleNamespace(user_id="ananya")

# The line added to the refund agent's instruction:
SEPARATE_RETURNS = (
    "If the customer returns items at different times, quote each return separately "
    "with quote_partial_return and add the refunds with the calculator, never in your head."
)


def refund(quantity: int) -> Decimal:
    return Decimal(
        quote_partial_return("WH-10399", "PEBBLE-MUG", quantity, False, ANANYA)["refund"]
    )


def test_two_now_and_one_later():
    assert refund(2) == Decimal("25.65")
    assert refund(1) == Decimal("12.82")  # fee 0.675 rounds half-up to 0.68
    assert refund(2) + refund(1) == Decimal("38.47")


def test_three_at_once_happens_to_match():
    # Each quote rounds its fee to the cent. Separately the fees are 1.35 + 0.68 = 2.03;
    # together the fee is 2.025, which also rounds up to 2.03. With other prices the
    # two answers can differ by a cent, which is why each return is quoted on its own.
    assert refund(3) == refund(2) + refund(1)
