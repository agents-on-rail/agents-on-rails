"""Chapter 8 exercise: file only conversations that reach the refund agent."""

from google.adk.agents.callback_context import CallbackContext

from wendlow_support.agents import refund_agent
from wendlow_support.archive import file_in_memory


async def file_refund_chat(callback_context: CallbackContext) -> None:
    """After the refund agent finishes: file this conversation in memory."""
    await file_in_memory(callback_context)


refund_agent_with_memory = refund_agent.model_copy(
    update={"after_agent_callback": file_refund_chat}
)

# Which design is better for Wendlow Home? Filing in log_ticket covers every conversation,
# whichever agent handled it, in one place the workflow guarantees to reach. Filing from a
# callback suits a single agent, but each new specialist would need its own callback.
