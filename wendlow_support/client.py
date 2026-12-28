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
    """Where a service keeps its data: from the environment, or in memory."""
    uri = os.environ.get(name, "").strip() or "memory://"
    if uri.startswith("sqlite:") and not uri.startswith("sqlite:///"):
        raise ValueError(f"{name}: sqlite needs three slashes, sqlite:///")
    return uri


def make_runner() -> Runner:
    """One Runner for the whole service, its services chosen by URI (Ch 17)."""
    services = get_service_registry()
    session_uri = service_uri("WENDLOW_SESSION_URI")
    sessions = services.create_session_service(session_uri)
    if sessions is None and "+" in session_uri.split(":")[0]:
        # A database that isn't in ADK's list, such as postgresql+asyncpg://.
        # Imported here: it needs sqlalchemy, which only the deployed image has.
        from google.adk.sessions import DatabaseSessionService

        sessions = DatabaseSessionService(db_url=session_uri)
    files = services.create_artifact_service(service_uri("WENDLOW_ARTIFACT_URI"))
    memory = services.create_memory_service(service_uri("WENDLOW_MEMORY_URI"))
    found = {"SESSION": sessions, "ARTIFACT": files, "MEMORY": memory}
    for name, service in found.items():
        if service is None:  # a mistyped address: stop, and don't print it
            raise ValueError(f"WENDLOW_{name}_URI isn't an address ADK knows")
    return Runner(
        app=app,
        session_service=sessions,
        artifact_service=files,
        memory_service=memory,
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


async def _still_waiting(runner, who: dict, item: dict) -> bool:
    """True if nobody has settled or canceled this request."""
    session = await runner.session_service.get_session(app_name=app.name, **who)
    return session is not None and item in waiting_requests(session)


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
    answered=None,  # Chapter 14: the request that a supervisor's message answers
) -> list[str]:
    """One run of the bot, for a new message or for a run that is resumed."""
    who = {"user_id": user_id, "session_id": session_id}
    replies = []
    async with LOCKS.setdefault(session_id, asyncio.Lock()):  # one at a time
        if answered and not await _still_waiting(runner, who, answered):
            raise LookupError("this request was already settled, or canceled")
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
            return await _close_failed_run(runner, who, run_id, message, replies)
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
CONTACT = "To reach our support team, email support@wendlowhome.example."


async def _close_failed_run(runner, who, run_id, message, replies) -> list[str]:
    """The run never reached log_ticket: log the ticket here, and answer the customer."""
    session = await runner.session_service.get_session(app_name=app.name, **who)
    state = session.state
    apology = sorry(session.events, run_id)  # names a refund that was already paid
    answers = replies or [apology]
    held = list(state.get("user:open_tickets") or [])
    changes = {"last_reply": apology}
    try:
        ticket = tickets.create_ticket(
            customer=state.get("user:customer_name"),
            order_id=state.get("order_id"),
            request=message_text(message) or state.get("request_text") or "",
            summary=apology,
            taken=held,
            run_id=run_id,
        )["ticket_id"]
        changes["last_ticket"] = ticket
        changes["user:open_tickets"] = [*held, *([] if ticket in held else [ticket])]
    except Exception:  # the ticket system is down too: nobody has this request
        log.exception("run %s has no ticket", run_id)
        answers = [*answers, CONTACT]
    # Nothing waits for a supervisor anymore: a person has the ticket, or they can ask again.
    changes["pending_refund"] = None  # Chapter 14
    actions = EventActions(state_delta=changes)
    note = Event(author=app.name, invocation_id=run_id, actions=actions)
    await runner.session_service.append_event(session, note)
    return answers


# [end:failed-run]


# [start:resume]
async def resume(
    runner: Runner,
    user_id: str,
    session_id: str,
    run_id: str,
) -> list[str]:
    """Finish a run that was cut off; return what the customer should see."""
    who = {"user_id": user_id, "session_id": session_id}
    sessions = runner.session_service
    session = await sessions.get_session(app_name=app.name, **who)
    if not session or run_id not in {e.invocation_id for e in session.events}:
        raise LookupError("no such conversation or run for this customer")
    return await _run(runner, **who, run_id=run_id)


# [end:resume]


# [start:decide]
async def decide(runner: Runner, item: dict, decision: dict) -> list[str]:
    """Send the answer into the waiting run; return what the customer sees."""
    # Checked before it is sent: ADK can't take back a bad answer.
    checked = Decision.model_validate(decision)
    if not may_decide(checked.supervisor, item["user_id"]):
        raise PermissionError(f"{checked.supervisor!r} can't decide this refund")
    who = {"user_id": item["user_id"], "session_id": item["session_id"]}
    response = types.FunctionResponse(
        id=item["call_id"],
        name="adk_request_input",
        response=checked.model_dump(),
    )
    part = types.Part(function_response=response)
    message = types.Content(role="user", parts=[part])
    # _run takes one answer at a time, and only while the request is waiting.
    run = {"run_id": item["invocation_id"], "answered": item}
    return await _run(runner, **who, message=message, **run)


# [end:decide]


def check_model_armor() -> None:
    """Stop if the template is only in .env: the bot was built before .env was read (Ch 16)."""
    name = "WENDLOW_MODEL_ARMOR_TEMPLATE"
    if os.environ.get(name) and not any(p.name == "model_armor" for p in app.plugins):
        sys.exit(f"Model Armor is off: {name} is only in .env. Set it with export, and try again.")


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
    check_model_armor()
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "olivia"))
