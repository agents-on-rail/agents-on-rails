"""Wendlow Home's support bot.

Chapter 4: a workflow. Every conversation follows the same route:
identify the customer, let the support agent answer, log a ticket.
"""

from google.adk import Workflow

from .agents import support_agent
from .nodes import identify_customer, log_ticket

# [start:workflow]
root_agent = Workflow(
    name="wendlow_support",
    edges=[("START", identify_customer, support_agent, log_ticket)],
)
# [end:workflow]
