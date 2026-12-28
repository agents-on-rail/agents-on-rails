"""Chapter 14 exercise: the customer confirms any refund over $100 before it is issued."""

from decimal import Decimal, InvalidOperation

from google.adk.tools import FunctionTool
from google.adk.tools.tool_context import ToolContext

from wendlow_support.agents import refund_agent
from wendlow_support.tools import issue_refund

CONFIRM_ABOVE = Decimal("100.00")


def needs_confirmation(order_id: str, amount: str, reason: str, tool_context: ToolContext) -> bool:
    """Ask the customer to confirm refunds over $100, and any amount we cannot read."""
    try:
        return Decimal(amount) > CONFIRM_ABOVE
    except (InvalidOperation, ValueError, TypeError):  # text, or nothing at all
        return True


confirmed_refund = FunctionTool(issue_refund, require_confirmation=needs_confirmation)

refund_agent_with_confirmation = refund_agent.model_copy(
    update={"tools": [confirmed_refund if t is issue_refund else t for t in refund_agent.tools]}
)
