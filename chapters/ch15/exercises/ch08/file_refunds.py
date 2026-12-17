"""Chapter 8 exercise: file only refund conversations in memory, from the refund agent."""

from google.adk.agents.callback_context import CallbackContext

from wendlow_support.agents import refund_agent


async def file_in_memory(callback_context: CallbackContext) -> None:
    """After the refund agent finishes: file this conversation in memory."""
    await callback_context.add_session_to_memory()
    return None


refund_agent_with_memory = refund_agent.model_copy(update={"after_agent_callback": file_in_memory})

# Which design is better for Wendlow Home? Filing in log_ticket covers every conversation,
# whichever agent handled it, in one place the workflow guarantees to reach. Filing from a
# callback suits a single agent, but each new specialist would need its own callback.
