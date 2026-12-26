"""Chapter 10 exercise: one return, or several? Quote each, and add the refunds exactly."""

from decimal import Decimal
from types import SimpleNamespace

from wendlow_support.tools import quote_partial_return

ANANYA = SimpleNamespace(user_id="ananya")

# The sentence added to the refund agent's instruction:
SEPARATE_RETURNS = (
    "If the customer returns items at different times, quote each return separately "
    "with quote_partial_return and add the refunds with the calculator, never in your head."
)


def refund(quantity):
    quote = quote_partial_return("WH-10399", "PEBBLE-MUG", quantity, False, ANANYA)
    return Decimal(quote["refund"])


def test_two_now_and_one_later():
    assert refund(2) + refund(1) == Decimal("38.47")


def test_three_together_happen_to_match():
    # Separately, the fees are 1.35 + 0.68 = 2.03. Together, the fee is 2.025,
    # which also rounds up to 2.03.
    assert refund(3) == refund(2) + refund(1)


def test_four_one_at_a_time_cost_two_cents():
    # One mug's fee, 0.675, is rounded up to 0.68 four times: 2.72 instead of 2.70.
    assert refund(4) - 4 * refund(1) == Decimal("0.02")
