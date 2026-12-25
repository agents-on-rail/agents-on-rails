"""Chapter 3 exercise: a tool that checks whether Wendlow Home delivers to a country."""

# The FAQ says "the UK, the US, most of the EU and India". The EU countries are our own choice.
DELIVERY_COUNTRIES = (
    "uk, united kingdom, great britain, england, scotland, wales, "
    "us, usa, united states, united states of america, india, "
    "austria, belgium, france, germany, ireland, italy, netherlands, portugal, spain, sweden"
).split(", ")


def check_delivery_area(country: str) -> dict:
    """Check whether Wendlow Home delivers to a country.

    Use this when a customer asks whether we deliver to them, or before
    discussing an order to a new country. The list of EU countries is this
    sample's own choice, not Wendlow Home's real one.

    Args:
        country: The country's name in English, for example "Spain".

    Returns:
        A dict with "status" ("delivers" or "unknown"). "unknown" means that
        the country is not on the list, or that its name is misspelled.
    """
    name = str(country or "").strip().lower().replace(".", "").removeprefix("the ")
    if not name:
        return {"status": "unknown", "message": "Ask the customer which country they mean."}
    if name in DELIVERY_COUNTRIES:
        return {"status": "delivers", "country": country}
    return {
        "status": "unknown",
        "message": f"'{country}' is not on the list. It may be misspelled, or we may not "
        "deliver there. Check with the customer, and offer to ask the team.",
    }
