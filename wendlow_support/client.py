"""Run the support bot from your own code, as a website's chat service would (Chapter 13).

Try it:  python -m wendlow_support.client olivia
"""

from __future__ import annotations

import asyncio
import os
import sys

from dotenv import find_dotenv, load_dotenv
from google.adk import Runner
from google.adk.agents.run_config import RunConfig
from google.adk.cli.service_registry import get_service_registry
from google.genai import types

from .agent import app
from .approval import Decision


# [start:runner]
def service_uri(name: str) -> str:
    """Where a service keeps its data, from the environment; in memory if not set."""
    return os.environ.get(name, "memory://")


def make_runner() -> Runner:
    """One Runner for the whole service, with services chosen by URI (Chapter 17).

    For example: WENDLOW_SESSION_URI=postgresql+asyncpg://..., WENDLOW_ARTIFACT_URI=gs://bucket,
    WENDLOW_MEMORY_URI=agentengine://... Locally, nothing needs setting.
    """
    services = get_service_registry()
    session_uri = service_uri("WENDLOW_SESSION_URI")
    # The registry knows postgresql:// but not postgresql+asyncpg://, and returns None for a
    # scheme it doesn't know. adk web and Cloud Run then use a database, so we do the same.
    sessions = services.create_session_service(session_uri)
    if sessions is None:
        # Imported here: it needs sqlalchemy, which only the deployed image installs.
        from google.adk.sessions.database_session_service import DatabaseSessionService

        sessions = DatabaseSessionService(db_url=session_uri)
    return Runner(
        app=app,
        session_service=sessions,
        artifact_service=services.create_artifact_service(service_uri("WENDLOW_ARTIFACT_URI")),
        memory_service=services.create_memory_service(service_uri("WENDLOW_MEMORY_URI")),
    )


# [end:runner]

# [start:ask]
SPECIALISTS = {"refund_agent", "technical_agent", "general_agent"}
CUSTOMER_FACING = SPECIALISTS | {"settle_refund"}  # Chapter 14: the supervisor's decision
CUSTOMER_FACING |= {"model"}  # Chapter 16: a plugin's reply before the run (emergency stop)
RUN_CONFIG = RunConfig(max_llm_calls=20)  # a runaway loop stops here, not on the bill
APPROVALS: list[dict] = []  # Chapter 14: the supervisors' queue (a real queue in production)


async def ask(
    runner: Runner, user_id: str, session_id: str, text: str, stop: asyncio.Event | None = None
) -> list[str]:
    """Send one customer message; return only what the customer should see."""
    message = types.Content(role="user", parts=[types.Part(text=text)])
    return await _run(runner, user_id, session_id, message, stop=stop)


def speaker(event) -> str:
    """The node that produced an event: function nodes' events carry the workflow as author."""
    path = event.node_info.path if event.node_info and event.node_info.path else ""
    return path.rsplit("/", 1)[-1].split("@")[0] if path else event.author


async def _run(runner, user_id, session_id, message, invocation_id=None, stop=None) -> list[str]:
    replies = []
    async for event in runner.run_async(
        user_id=user_id,
        session_id=session_id,
        new_message=message,
        invocation_id=invocation_id,  # Chapter 14: resume the run that is waiting
        run_config=RUN_CONFIG,
        abort_signal=stop,  # set this event to stop the run, for example if the customer leaves
    ):
        if speaker(event) in CUSTOMER_FACING and event.is_final_response() and event.content:
            replies += [p.text for p in event.content.parts if p.text and not p.thought]
        for call in event.get_function_calls():
            if call.name == "adk_request_input":  # a supervisor is needed: not for the customer
                APPROVALS.append(
                    {
                        "user_id": user_id,
                        "session_id": session_id,
                        "invocation_id": event.invocation_id,
                        "call_id": call.id,
                        "message": call.args.get("message"),
                        "payload": call.args.get("payload"),
                    }
                )
    return replies


# [end:ask]


# [start:decide]
async def decide(runner: Runner, item: dict, decision: dict) -> list[str]:
    """The supervisor's answer goes back into the waiting run; returns what the customer sees."""
    # Checked before it is sent: ADK stores an answer first, and can't take a bad one back.
    checked = Decision.model_validate(decision).model_dump()
    response = types.FunctionResponse(
        id=item["call_id"], name="adk_request_input", response=checked
    )
    message = types.Content(role="user", parts=[types.Part(function_response=response)])
    return await _run(
        runner, item["user_id"], item["session_id"], message, invocation_id=item["invocation_id"]
    )


# [end:decide]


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
