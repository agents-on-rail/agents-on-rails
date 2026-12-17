"""Chapter 17 exercise: a monthly model-cost estimate from your own measurements.

Fill the prices in from Google's current pricing page for the models in models.py; they
change, so this file holds none. Token counts come from the gen_ai.client.token.usage
metric, or from the token_usage_v1 figures in an evaluation run (Chapter 15).
"""

from dataclasses import dataclass
from decimal import Decimal


@dataclass
class Usage:
    model: str
    input_tokens_per_conversation: int
    output_tokens_per_conversation: int  # including thinking tokens, billed as output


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
    return total.quantize(Decimal("0.01"))
