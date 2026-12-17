"""Chapter 3 exercise: a tool that checks whether Wendlow Home delivers to a country."""

DELIVERY_COUNTRIES = {
    "uk",
    "united kingdom",
    "us",
    "usa",
    "united states",
    "india",
    "austria",
    "belgium",
    "france",
    "germany",
    "ireland",
    "italy",
    "netherlands",
    "portugal",
    "spain",
    "sweden",
}


def check_delivery_area(country: str) -> dict:
    """Check whether Wendlow Home delivers to a country.

    Use this when a customer asks whether we deliver to them, or before
    discussing an order to a new country.

    Args:
        country: The country's name in English, for example "Spain".

    Returns:
        A dict with "status" ("delivers", "does_not_deliver" or "unknown").
    """
    name = country.strip().lower()
    if not name:
        return {"status": "unknown", "message": "Ask the customer which country they mean."}
    if name in DELIVERY_COUNTRIES:
        return {"status": "delivers", "country": country}
    return {
        "status": "unknown",
        "message": f"'{country}' is not on the delivery list. Check the spelling with the "
        "customer, and offer to ask the team.",
    }
