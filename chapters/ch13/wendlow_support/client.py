"""Run the support bot from your own code, as a website's chat service would (Chapter 13).

Try it:  python -m wendlow_support.client olivia
"""

from __future__ import annotations

import asyncio
import logging
import sys
from weakref import WeakValueDictionary

from dotenv import find_dotenv, load_dotenv
from google.adk import Runner
from google.adk.agents.run_config import RunConfig
from google.adk.artifacts import InMemoryArtifactService
from google.adk.events import Event, EventActions
from google.adk.memory import InMemoryMemoryService
from google.adk.sessions import InMemorySessionService
from google.genai import types

from services import tickets

from .agent import app
from .callbacks import sorry
from .nodes import message_text

log = logging.getLogger(__name__)


# [start:runner]
def make_runner() -> Runner:
    """One Runner for the whole service. Chapter 17 swaps in lasting services."""
    return Runner(
        app=app,
        session_service=InMemorySessionService(),
        artifact_service=InMemoryArtifactService(),
        memory_service=InMemoryMemoryService(),
    )


# [end:runner]

# [start:ask]
SPECIALISTS = {"refund_agent", "technical_agent", "general_agent"}
RUN_CONFIG = RunConfig(max_llm_calls=20)  # a runaway loop stops here


def for_customer(event) -> list[str]:
    """What the customer should see of one event: usually nothing."""
    if event.author not in SPECIALISTS or not event.is_final_response():
        return []
    parts = event.content.parts if event.content else None
    return [p.text for p in parts or [] if p.text and not p.thought]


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
            return await _close_failed_run(runner, who, run_id, message, replies)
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
