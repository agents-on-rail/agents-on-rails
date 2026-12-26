"""Run the support bot from your own code, as a website's chat service would (Chapter 13).

Try it:  python -m wendlow_support.client olivia
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys
from weakref import WeakValueDictionary

from dotenv import find_dotenv, load_dotenv
from google.adk import Runner
from google.adk.agents.run_config import RunConfig
from google.adk.cli.service_registry import get_service_registry
from google.adk.events import Event, EventActions
from google.genai import types

from services import tickets

from .agent import app
from .approval import Decision, may_decide
from .callbacks import sorry
from .nodes import message_text

log = logging.getLogger(__name__)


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
# Chapter 14: settle_refund tells the customer the supervisor's decision.
CUSTOMER_FACING = SPECIALISTS | {"settle_refund"}
CUSTOMER_FACING |= {"model"}  # Chapter 16: a plugin's reply before the run (emergency stop)
RUN_CONFIG = RunConfig(max_llm_calls=20)  # a runaway loop stops here
APPROVALS: list[dict] = []  # the supervisors' queue: a real one in production


def speaker(event) -> str:
    """The node that made an event: a function node's author is the workflow."""
    path = event.node_info.path if event.node_info else ""
    return path.rsplit("/", 1)[-1].split("@")[0] if path else event.author


def for_customer(event) -> list[str]:
    """What the customer should see of one event: usually nothing."""
    if speaker(event) not in CUSTOMER_FACING or not event.is_final_response():
        return []
    parts = event.content.parts if event.content else None
    return [p.text for p in parts or [] if p.text and not p.thought]


def waiting_requests(session) -> list[dict]:
    """The questions for a supervisor that this conversation is waiting on."""
    return [
        {
            "user_id": session.user_id,
            "session_id": session.id,
            "invocation_id": event.invocation_id,
            "call_id": call.id,
            "message": call.args.get("message"),
            "payload": call.args.get("payload"),
        }
        for event in session.events
        if session.state.get(f"refund_waiting:{event.invocation_id}")
        for call in event.get_function_calls()
        if call.name == "adk_request_input"
    ]


async def _queue_approvals(runner, who: dict) -> None:
    """Keep the supervisors' queue up to date with one conversation."""
    session = await runner.session_service.get_session(app_name=app.name, **who)
    now = waiting_requests(session) if session else []
    this = who["session_id"]
    # Settled and canceled requests leave the queue. The rest keep their place.
    keep = [i for i in APPROVALS if i["session_id"] != this or i in now]
    APPROVALS[:] = keep + [i for i in now if i not in keep]


async def ask(
    runner: Runner,
    user_id: str,
    session_id: str,
    text: str,
    stop: asyncio.Event | None = None,  # set it to stop the run
) -> list[str]:
    """Send one customer message; return only what the customer should see."""
    message = types.Content(role="user", parts=[types.Part(text=text)])
    return await _run(runner, user_id, session_id, message, stop=stop)


# [end:ask]

# [start:run]
# One lock for each conversation, forgotten when nobody is using it.
LOCKS: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()


async def _run(
    runner,
    user_id,
    session_id,
    message=None,
    run_id=None,
    stop=None,
) -> list[str]:
    """One run of the bot, for a new message or for a run that is resumed."""
    who = {"user_id": user_id, "session_id": session_id}
    replies = []
    async with LOCKS.setdefault(session_id, asyncio.Lock()):  # one at a time
        try:
            async for event in runner.run_async(
                **who,
                new_message=message,
                invocation_id=run_id,
                run_config=RUN_CONFIG,
                abort_signal=stop,
            ):
                run_id = event.invocation_id
                replies += for_customer(event)
        except Exception:  # too many model calls, or a tool that failed
            if run_id is None:
                raise  # nothing ran: a mistake in our own code
            log.exception("run %s failed", run_id)
            apology = await _close_failed_run(runner, who, run_id, message)
            return replies or [apology]
        finally:
            await _queue_approvals(runner, who)  # Chapter 14
        stopped = stop is not None and stop.is_set()
        if message_text(message) and not replies and not stopped:
            sessions = runner.session_service
            session = await sessions.get_session(app_name=app.name, **who)
            replies = [sorry(session.events, run_id)]  # the model said nothing
    return replies


# [end:run]


# [start:failed-run]
async def _close_failed_run(runner, who, run_id, message) -> str:
    """The run never reached log_ticket: log the ticket here, and word the apology."""
    session = await runner.session_service.get_session(app_name=app.name, **who)
    state = session.state
    reply = sorry(session.events, run_id)  # names a refund that was already paid
    held = list(state.get("user:open_tickets") or [])
    ticket = tickets.create_ticket(
        customer=state.get("user:customer_name"),
        order_id=state.get("order_id"),
        request=message_text(message) or state.get("request_text") or "",
        summary=reply,
        taken=held,
        run_id=run_id,
    )["ticket_id"]
    changes = {
        "last_ticket": ticket,
        "last_reply": reply,
        "user:open_tickets": [*held, *([] if ticket in held else [ticket])],
        "pending_refund": None,  # Chapter 14: a person has the ticket now
    }
    actions = EventActions(state_delta=changes)
    note = Event(author=app.name, invocation_id=run_id, actions=actions)
    await runner.session_service.append_event(session, note)
    return reply


# [end:failed-run]


# [start:resume]
async def resume(
    runner: Runner,
    user_id: str,
    session_id: str,
    run_id: str,
) -> list[str]:
    """Finish a run that was cut off; return what the customer should see."""
    return await _run(runner, user_id, session_id, run_id=run_id)


# [end:resume]


# [start:decide]
async def decide(runner: Runner, item: dict, decision: dict) -> list[str]:
    """Send the answer into the waiting run; return what the customer sees."""
    # Checked before it is sent: ADK can't take back a bad answer.
    checked = Decision.model_validate(decision)
    if not may_decide(checked.supervisor, item["user_id"]):
        raise PermissionError(f"{checked.supervisor!r} can't decide this refund")
    who = {"user_id": item["user_id"], "session_id": item["session_id"]}
    sessions = runner.session_service
    session = await sessions.get_session(app_name=app.name, **who)
    if session is None or item not in waiting_requests(session):
        raise LookupError("this request was already settled, or canceled")
    response = types.FunctionResponse(
        id=item["call_id"],
        name="adk_request_input",
        response=checked.model_dump(),
    )
    part = types.Part(function_response=response)
    message = types.Content(role="user", parts=[part])
    run_id = item["invocation_id"]
    return await _run(runner, **who, message=message, run_id=run_id)


# [end:decide]


def _typed() -> str:
    """The customer's next line. Ctrl+D ends the chat, as "quit" does."""
    try:
        return input("You: ").strip() or _typed()
    except EOFError:
        return "quit"


async def main(user_id: str) -> None:
    runner = make_runner()
    session = await runner.session_service.create_session(app_name=app.name, user_id=user_id)
    print("Wendlow Home support. Type 'quit' to leave.")
    while (text := _typed()) != "quit":
        for reply in await ask(runner, user_id, session.id, text):
            print("Wendlow:", reply)


if __name__ == "__main__":
    # adk web and adk run read .env for you; plain Python doesn't. This looks in the current
    # folder and each one above it, as they do, so it finds ~/agents-on-rails/.env.
    load_dotenv(find_dotenv(usecwd=True))
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "olivia"))
