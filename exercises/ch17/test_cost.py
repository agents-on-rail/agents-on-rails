from decimal import Decimal

from exercises.ch17.cost import Usage, monthly_cost

# Made-up prices, to test the arithmetic only. Use real ones from Google's pricing page.
PRICES = {
    "fast": (Decimal("0.10"), Decimal("0.40")),
    "standard": (Decimal("0.50"), Decimal("3.00")),
}


def test_classifier_is_a_small_share_of_the_bill():
    classify = Usage("fast", 400, 10)
    refund = Usage("standard", 6_000, 800)
    total = monthly_cost([classify, refund], 30_000, PRICES)
    classifier_only = monthly_cost([classify], 30_000, PRICES)
    assert total == Decimal("163.32")
    assert classifier_only == Decimal("1.32")


def test_half_a_cent_rounds_up_and_averages_may_have_decimals():
    usage = Usage("fast", Decimal("50000"), 0)
    assert monthly_cost([usage], 1, PRICES) == Decimal("0.01")
    assert monthly_cost([Usage("fast", Decimal("412.5"), 0)], 1_000, PRICES) == Decimal("0.04")
