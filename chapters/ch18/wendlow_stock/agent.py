"""The warehouse team's stock agent: built on the platform, offered to others over A2A (Ch 18)."""

from google.adk import Agent

from wendlow_platform import AgentRecord, build_app
from wendlow_support.models import fast_model

STOCK = {"HARLOW-BLENDER": 42, "SMART-KETTLE": 0, "CALDER-SOFA-3": 3, "PEBBLE-MUG": 380}


def check_stock(sku: str) -> dict:
    """How many of an item are in the warehouse now.

    Args:
        sku: The item's code, for example "PEBBLE-MUG".

    Returns:
        A dict with "status" and, when "found", "in_stock" (a number).
    """
    if sku not in STOCK:
        return {"status": "not_found", "message": f"No item {sku}."}
    return {"status": "found", "sku": sku, "in_stock": STOCK[sku]}


# [start:stock-agent]
root_agent = Agent(
    name="stock_agent",
    model=fast_model,
    description="Says how many of an item Wendlow Home has in stock.",
    instruction="Answer stock questions with check_stock. Give the number; never guess.",
    tools=[check_stock],
)

app = build_app(
    AgentRecord(
        name="wendlow_stock",
        owner="Warehouse systems lead",
        purpose="Tells other agents and staff how many of an item are in stock.",
        risk="low",
        data=("stock levels",),
    ),
    root_agent,
    allowed_tools={"stock_agent": {"check_stock"}},
)
# [end:stock-agent]
