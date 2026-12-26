"""Chapter 17 exercise: a monthly model-cost estimate from your own measurements.

Fill the prices in from Google's current pricing page for the models in models.py; they
change, so this file holds none. Token counts for each agent come from the
gen_ai.client.token.usage metric. Write an average with decimals as Decimal("412.5").
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal


@dataclass
class Usage:
    model: str
    input_tokens_per_conversation: int | Decimal  # an average may have decimals
    output_tokens_per_conversation: int | Decimal  # with thinking, billed as output


def monthly_cost(
    usages: list[Usage],
    conversations_per_month: int,
    price_per_million: dict[str, tuple[Decimal, Decimal]],  # model -> (input, output) in US$
) -> Decimal:
    """Total US$ per month, to the cent."""
    total = Decimal(0)
    for u in usages:
        price_in, price_out = price_per_million[u.model]
        per_conversation = (
            u.input_tokens_per_conversation * price_in
            + u.output_tokens_per_conversation * price_out
        ) / Decimal(1_000_000)
        total += per_conversation * conversations_per_month
    return total.quantize(Decimal("0.01"), ROUND_HALF_UP)
