"""Wendlow Home's support bot.

Chapter 5: the workflow routes each message to one specialist agent,
and every branch ends at the ticket log.
"""

from google.adk import Workflow
from google.adk.workflow import DEFAULT_ROUTE

from .agents import classifier, general_agent, refund_agent, technical_agent
from .nodes import identify_customer, log_ticket, route_request

# [start:workflow]
root_agent = Workflow(
    name="wendlow_support",
    edges=[
        (
            "START",
            identify_customer,
            classifier,
            route_request,
            {
                "refund": refund_agent,
                "technical": technical_agent,
                DEFAULT_ROUTE: general_agent,
            },
        ),
        (refund_agent, log_ticket),
        (technical_agent, log_ticket),
        (general_agent, log_ticket),
    ],
)
# [end:workflow]
