"""The sales team's agent: it asks the warehouse's stock agent over A2A (Chapter 18)."""

import os

from google.adk import Agent
from google.adk.agents.remote_a2a_agent import (
    AGENT_CARD_WELL_KNOWN_PATH,
    RemoteA2aAgent,
)
from google.adk.models import Gemini
from google.adk.tools.agent_tool import AgentTool

from wendlow_platform import AgentRecord, build_app
from wendlow_platform.models import SETTINGS

# [start:sales-agent]
STOCK_URL = os.environ.get("WENDLOW_STOCK_URL", "http://localhost:8001")

stock = RemoteA2aAgent(
    name="stock",
    description="Says how many of an item Wendlow Home has in stock.",
    agent_card=STOCK_URL + AGENT_CARD_WELL_KNOWN_PATH,
    timeout=30,  # seconds; without it, a customer could wait 10 minutes
    use_legacy=False,
)

root_agent = Agent(
    name="sales_agent",
    model=Gemini(model="gemini-3.8-flash", **SETTINGS),
    instruction=(
        "You answer customers' questions about Wendlow Home's products. "
        "For how many are in stock, ask stock. Send it only the item and the "
        "question, never anything about the customer. If it can't answer, say so."
    ),
    tools=[AgentTool(agent=stock)],  # a tool, not a sub-agent
)

app = build_app(
    AgentRecord(
        name="wendlow_sales",
        owner="Sales operations lead",
        purpose="Answers customers' questions about products and stock.",
        risk="medium",  # customers type their names and addresses to it
        data=("stock levels", "conversations"),
    ),
    root_agent,
    allowed_tools={"sales_agent": {"stock"}},
)
# [end:sales-agent]
