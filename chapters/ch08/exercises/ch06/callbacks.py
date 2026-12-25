"""Chapter 6 exercise: record issued refunds, and refuse refunds outside the return window."""

from __future__ import annotations

from google.adk.tools.base_tool import BaseTool
from google.adk.tools.tool_context import ToolContext

from services import orders
from wendlow_support.callbacks import refund_limit_guard
from wendlow_support.policy import RETURN_WINDOW_DAYS


def record_refund(
    tool: BaseTool, args: dict, tool_context: ToolContext, tool_response: dict
) -> dict | None:
    """After every tool call: remember successful refunds. Never changes the result."""
    if tool.name == "issue_refund" and tool_response.get("status") == "refunded":
        issued = list(tool_context.state.get("refunds_issued") or [])  # None after an undo
        refund = {"refund_id": tool_response["refund_id"], "amount": tool_response["amount"]}
        if refund not in issued:  # the same request twice is still one refund
            tool_context.state["refunds_issued"] = [*issued, refund]
    return None


def refund_guard_with_window(tool: BaseTool, args: dict, tool_context: ToolContext):
    """The limit guard, plus: no refunds for orders delivered more than 30 days ago."""
    blocked = refund_limit_guard(tool, args, tool_context)
    if blocked is not None or tool.name != "issue_refund":
        return blocked
    order = orders.get_order(str(args.get("order_id", "")))
    if order is None:  # fail closed
        return {"status": "blocked", "message": f"There is no order {args.get('order_id')}."}
    if order["delivered_days_ago"] > RETURN_WINDOW_DAYS:
        return {"status": "blocked", "message": "This order is outside the 30-day return window."}
    return None
