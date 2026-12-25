"""Chapter 5 exercise: a fourth route for account requests."""

from typing import Literal

from google.adk import Agent, Event, Workflow
from google.adk.workflow import DEFAULT_ROUTE
from pydantic import BaseModel

from wendlow_support.agents import VOICE, general_agent, refund_agent, technical_agent
from wendlow_support.models import standard_model
from wendlow_support.nodes import identify_customer, log_ticket
from wendlow_support.tools import search_faq


class RequestType(BaseModel):
    category: Literal["refund", "technical", "account", "general"]


classifier = Agent(
    name="classifier",
    model=standard_model,
    instruction="Classify the customer's message. account: address changes or deleting "
    "an account. Reply only with the category.",
    output_schema=RequestType,
    include_contents="none",
)

account_agent = Agent(
    name="account_agent",
    model=standard_model,
    description="Handles address changes and account deletion requests.",
    include_contents="default",  # the whole conversation, not only this step's input
    instruction=VOICE + "\nYour job: account requests. Explain the steps from the FAQ.\n",
    tools=[search_faq],
)

ROUTES = {"refund", "technical", "account", "general"}


def route_request(node_input: dict) -> Event:
    category = node_input.get("category") if isinstance(node_input, dict) else None
    return Event(route=category if category in ROUTES else "general")


def build(account_in_map: bool = True) -> Workflow:
    """With account_in_map=False the route "account" matches nothing, so DEFAULT_ROUTE
    sends the message to the general agent. (Leaving the edge from account_agent in
    place would make ADK reject the graph: the agent would be unreachable from START.)"""
    routes = {"refund": refund_agent, "technical": technical_agent, DEFAULT_ROUTE: general_agent}
    edges = [
        ("START", identify_customer, classifier, route_request, routes),
        (refund_agent, log_ticket),
        (technical_agent, log_ticket),
        (general_agent, log_ticket),
    ]
    if account_in_map:
        routes["account"] = account_agent
        edges.append((account_agent, log_ticket))
    return Workflow(name="wendlow_support", edges=edges)
