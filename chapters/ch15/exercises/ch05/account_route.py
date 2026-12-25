"""Chapter 5 exercise: a fourth route for account requests."""

from typing import Literal, get_args

from google.adk import Agent, Event, Workflow
from google.adk.workflow import DEFAULT_ROUTE
from pydantic import BaseModel, field_validator

from wendlow_support.agents import VOICE, general_agent, refund_agent, technical_agent
from wendlow_support.models import standard_model
from wendlow_support.nodes import identify_customer, log_ticket
from wendlow_support.tools import search_faq

Category = Literal["refund", "technical", "account", "general"]


class RequestType(BaseModel):
    category: Category

    @field_validator("category", mode="before")
    @classmethod
    def unknown_is_general(cls, value):
        return value if value in get_args(Category) else "general"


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
    include_contents="default",  # the customer's messages, and its own replies
    instruction=VOICE
    + """
Your job: account requests. Explain the steps from the FAQ.
You cannot change an address or delete an account. Never say that you have.
Offer to pass the request to the support team.
""",
    tools=[search_faq],
)

ROUTES = {"refund", "technical", "account", "general"}


def route_request(node_input: dict | None) -> Event:
    category = (node_input or {}).get("category")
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
