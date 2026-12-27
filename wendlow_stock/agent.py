"""The warehouse team's stock agent: built on the platform, offered to others over A2A (Ch 18)."""

import re

from google.adk import Agent
from google.adk.models import Gemini

from wendlow_platform import AgentRecord, build_app
from wendlow_platform.models import SETTINGS

STOCK = {  # item code: (name, how many)
    "HARLOW-BLENDER": ("Harlow blender", 42),
    "SMART-KETTLE": ("Smart kettle", 0),
    "CALDER-SOFA-3": ("Calder three-seat sofa", 3),
    "PEBBLE-MUG": ("Pebble stoneware mug", 380),
}


def _words(text: str) -> set[str]:
    return {word.rstrip("s") for word in re.findall(r"[a-z0-9]+", text.lower())}


def check_stock(item: str) -> dict:
    """How many of an item are in the warehouse now.

    Args:
        item: The item's code, for example "PEBBLE-MUG", or its name.

    Returns:
        A dict with "status". When "found", "in_stock" is the number. When
        "not_found", "similar" lists the codes and names of items like it, if any.
        If one of them is the item asked for, call again with its code.
    """
    item = str(item)  # a model may send a number
    code = re.sub(r"\s+", "-", item.strip().upper())
    if code not in STOCK:
        names = {c: name for c, (name, _) in STOCK.items()}
        similar = {c: name for c, name in names.items() if _words(item) & _words(name)}
        exact = [c for c, name in similar.items() if _words(item) == _words(name)]
        if len(exact) != 1:
            return {"status": "not_found", "message": f"No item {item}.", "similar": similar}
        code = exact[0]
    name, in_stock = STOCK[code]
    return {"status": "found", "item": code, "name": name, "in_stock": in_stock}


# [start:stock-agent]
root_agent = Agent(
    name="stock_agent",
    model=Gemini(model="gemini-3.5-flash-lite", **SETTINGS),
    description="Says how many of an item Wendlow Home has in stock.",
    instruction="Answer stock questions with check_stock. Never guess a number.",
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
