"""Chapter 13 exercise: show the customer their ticket number, read from the event stream."""

from google.adk import Runner
from google.genai import types

from wendlow_support.client import RUN_CONFIG, SPECIALISTS


async def ask_with_ticket(
    runner: Runner, user_id: str, session_id: str, text: str
) -> tuple[list[str], str | None]:
    """Like client.ask, but also return the ticket ID that log_ticket recorded, if any."""
    message = types.Content(role="user", parts=[types.Part(text=text)])
    replies, ticket = [], None
    async for event in runner.run_async(
        user_id=user_id, session_id=session_id, new_message=message, run_config=RUN_CONFIG
    ):
        if event.author in SPECIALISTS and event.is_final_response() and event.content:
            replies += [p.text for p in event.content.parts if p.text and not p.thought]
        # State changes travel on events: no need to read the session afterwards.
        ticket = event.actions.state_delta.get("last_ticket", ticket)
    return replies, ticket
