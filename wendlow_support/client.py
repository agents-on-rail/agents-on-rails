"""Run the support bot from your own code, as a website's chat service would (Chapter 13).

Try it:  python -m wendlow_support.client olivia
"""

from __future__ import annotations

import asyncio
import sys

from dotenv import find_dotenv, load_dotenv
from google.adk import Runner
from google.adk.agents.run_config import RunConfig
from google.adk.artifacts import InMemoryArtifactService
from google.adk.memory import InMemoryMemoryService
from google.adk.sessions import InMemorySessionService
from google.genai import types

from .agent import app


# [start:runner]
def make_runner() -> Runner:
    """One Runner for the whole service. Swap the in-memory services for real ones in production."""
    return Runner(
        app=app,
        session_service=InMemorySessionService(),
        artifact_service=InMemoryArtifactService(),
        memory_service=InMemoryMemoryService(),
    )


# [end:runner]

# [start:ask]
SPECIALISTS = {"refund_agent", "technical_agent", "general_agent"}
RUN_CONFIG = RunConfig(max_llm_calls=20)  # a runaway loop stops here, not on the bill


async def ask(
    runner: Runner, user_id: str, session_id: str, text: str, stop: asyncio.Event | None = None
) -> list[str]:
    """Send one customer message; return only what the customer should see."""
    message = types.Content(role="user", parts=[types.Part(text=text)])
    replies = []
    async for event in runner.run_async(
        user_id=user_id,
        session_id=session_id,
        new_message=message,
        run_config=RUN_CONFIG,
        abort_signal=stop,  # set this event to stop the run, for example if the customer leaves
    ):
        if event.author in SPECIALISTS and event.is_final_response() and event.content:
            replies += [p.text for p in event.content.parts if p.text and not p.thought]
    return replies


# [end:ask]


async def main(user_id: str) -> None:
    runner = make_runner()
    session = await runner.session_service.create_session(app_name=app.name, user_id=user_id)
    print("Wendlow Home support. Type 'quit' to leave.")
    while (text := input("You: ").strip()) != "quit":
        for reply in await ask(runner, user_id, session.id, text):
            print("Wendlow:", reply)


if __name__ == "__main__":
    # adk web and adk run read .env for you; plain Python doesn't. This looks in the current
    # folder and each one above it, as they do, so it finds ~/agents-on-rails/.env.
    load_dotenv(find_dotenv(usecwd=True))
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "olivia"))
