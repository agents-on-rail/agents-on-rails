"""Chapter 14: a refund the guard stopped waits for a supervisor, then is carried out or not."""

import asyncio
from decimal import Decimal

import pytest
from google.adk import Runner, Workflow
from google.adk.apps import App
from google.adk.apps.app import ResumabilityConfig
from google.adk.artifacts import InMemoryArtifactService
from google.adk.sessions import InMemorySessionService
from google.genai import types
from pydantic import ValidationError

from services import payments
from tests.fakes import ScriptedLlm
from wendlow_support import agents, client
from wendlow_support.approval import ask_supervisor, settle_refund
from wendlow_support.nodes import identify_customer, log_ticket

# As in the story: a leg cracked in transit, and Sofía attaches a photo.
SOFA = {"order_id": "WH-10452", "amount": "2299.00", "reason": "arrived with a cracked leg"}
PHOTO = types.Part.from_bytes(data=b"\xff\xd8\xff\xe0 a photo", mime_type="image/jpeg")


def runner_with(refund_replies) -> Runner:
    refund = agents.refund_agent.model_copy(update={"model": ScriptedLlm(replies=refund_replies)})
    wf = Workflow(
        name="wendlow_support",
        edges=[("START", identify_customer, refund, ask_supervisor, settle_refund, log_ticket)],
    )
    app = App(
        name="wendlow_support",
        root_agent=wf,
        resumability_config=ResumabilityConfig(is_resumable=True),
    )
    return Runner(
        app=app,
        session_service=InMemorySessionService(),
        artifact_service=InMemoryArtifactService(),
    )


async def sofia_asks(runner, photo=True):
    client.APPROVALS.clear()
    session = await runner.session_service.create_session(
        app_name="wendlow_support", user_id="sofia"
    )
    if photo:
        await runner.artifact_service.save_artifact(
            app_name="wendlow_support",
            user_id="sofia",
            session_id=session.id,
            filename="cracked-sofa-leg.jpg",
            artifact=PHOTO,
        )
    replies = await client.ask(runner, "sofia", session.id, "Refund my sofa WH-10452")
    return session, replies


def blocked_then_told():
    return [("issue_refund", SOFA), "I've passed this to our team for approval."]


@pytest.mark.asyncio
async def test_large_refund_waits_for_a_supervisor():
    before = len(payments.REFUNDS)
    runner = runner_with(blocked_then_told())
    _, replies = await sofia_asks(runner)
    assert replies == ["I've passed this to our team for approval."]
    assert len(client.APPROVALS) == 1 and client.APPROVALS[0]["payload"]["amount"] == "2299.00"
    assert len(payments.REFUNDS) == before  # nothing paid while waiting


@pytest.mark.asyncio
async def test_supervisor_approves_and_the_refund_is_issued():
    runner = runner_with(blocked_then_told())
    session, _ = await sofia_asks(runner)
    item = client.APPROVALS.pop()
    replies = await client.decide(runner, item, {"approved": True, "supervisor": "khushi"})
    assert len(replies) == 1 and "is approved (R-" in replies[0]
    state = (
        await runner.session_service.get_session(
            app_name="wendlow_support", user_id="sofia", session_id=session.id
        )
    ).state
    assert state["pending_refund"] is None and state["last_ticket"].startswith("T-")


@pytest.mark.asyncio
async def test_customer_cannot_approve_their_own_refund():
    before = len(payments.REFUNDS)
    runner = runner_with(blocked_then_told())
    await sofia_asks(runner)
    item = client.APPROVALS.pop()
    replies = await client.decide(runner, item, {"approved": True, "supervisor": "sofia"})
    assert "could not approve" in replies[0]
    assert len(payments.REFUNDS) == before


@pytest.mark.asyncio
async def test_nonsense_decision_is_refused():
    runner = runner_with(blocked_then_told())
    await sofia_asks(runner)
    item = client.APPROVALS.pop()
    with pytest.raises(ValidationError):  # refused before it is sent
        await client.decide(runner, item, {"ok": "sure"})
    replies = await client.decide(runner, item, {"approved": True, "supervisor": "khushi"})
    assert "is approved (R-" in replies[0]  # so the refund can still be settled


@pytest.mark.asyncio
async def test_small_refund_needs_no_supervisor():
    runner = runner_with([("issue_refund", {**SOFA, "amount": "100.00"}), "Done: refunded."])
    _, replies = await sofia_asks(runner)
    assert replies == ["Done: refunded."] and client.APPROVALS == []


@pytest.mark.asyncio
async def test_an_approval_still_needs_the_photo():
    before = len(payments.REFUNDS)
    runner = runner_with(blocked_then_told())
    await sofia_asks(runner, photo=False)
    item = client.APPROVALS.pop()
    replies = await client.decide(runner, item, {"approved": True, "supervisor": "khushi"})
    assert "approved, but could not be issued yet" in replies[0]  # the photo check ran again
    assert len(payments.REFUNDS) == before


@pytest.mark.asyncio
async def test_a_supervisor_may_type_their_name_in_any_case():
    runner = runner_with(blocked_then_told())
    await sofia_asks(runner)
    item = client.APPROVALS.pop()
    replies = await client.decide(runner, item, {"approved": True, "supervisor": " Khushi "})
    assert "is approved (R-" in replies[0]


@pytest.mark.asyncio
async def test_an_extra_argument_from_the_model_does_not_stop_an_approved_refund():
    runner = runner_with([("issue_refund", {**SOFA, "currency": "USD"}), "Passed on."])
    await sofia_asks(runner)
    item = client.APPROVALS.pop()
    replies = await client.decide(runner, item, {"approved": True, "supervisor": "khushi"})
    assert "is approved (R-" in replies[0]


@pytest.mark.asyncio
async def test_an_approval_covers_only_the_total_the_supervisor_was_shown():
    asked = {**SOFA, "amount": "600.00"}
    runner = runner_with([("issue_refund", asked), "Passed on."])
    await sofia_asks(runner)
    item = client.APPROVALS.pop()
    payments.send_refund("WH-10452", Decimal("490.00"), "another chat", "other-run")
    before = len(payments.REFUNDS)
    replies = await client.decide(runner, item, {"approved": True, "supervisor": "khushi"})
    assert "could not be issued yet" in replies[0] and len(payments.REFUNDS) == before


@pytest.mark.asyncio
async def test_two_refunds_asked_for_at_the_same_moment_can_both_be_settled():
    chair = {**SOFA, "amount": "800.00"}
    runner = runner_with(
        [("issue_refund", SOFA), ("issue_refund", chair), "Passed on.", "Passed on."]
    )
    client.APPROVALS.clear()
    session = await runner.session_service.create_session(
        app_name="wendlow_support", user_id="sofia"
    )
    await asyncio.gather(
        client.ask(runner, "sofia", session.id, "Refund my sofa WH-10452"),
        client.ask(runner, "sofia", session.id, "And part of WH-10452"),
    )
    declined = {"approved": False, "supervisor": "khushi"}
    for item in list(client.APPROVALS):
        assert "could not approve" in (await client.decide(runner, item, declined))[0]
