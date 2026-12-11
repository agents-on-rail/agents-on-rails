"""Chapter 14: a refund the guard stopped waits for a supervisor, then is carried out or not."""

import pytest
from google.adk import Runner, Workflow
from google.adk.apps import App
from google.adk.apps.app import ResumabilityConfig
from google.adk.artifacts import InMemoryArtifactService
from google.adk.sessions import InMemorySessionService
from google.adk.workflow._errors import WorkflowDataError

from services import payments
from tests.fakes import ScriptedLlm
from wendlow_support import agents, client
from wendlow_support.approval import ask_supervisor, settle_refund
from wendlow_support.nodes import identify_customer, log_ticket

SOFA = {"order_id": "WH-10452", "amount": "2299.00", "reason": "wrong colour sent"}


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


async def sofia_asks(runner):
    client.APPROVALS.clear()
    session = await runner.session_service.create_session(
        app_name="wendlow_support", user_id="sofia"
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
    with pytest.raises(WorkflowDataError):  # ADK checks the reply against Decision
        await client.decide(runner, item, {"ok": "sure"})


@pytest.mark.asyncio
async def test_small_refund_needs_no_supervisor():
    runner = runner_with([("issue_refund", {**SOFA, "amount": "100.00"}), "Done: refunded."])
    _, replies = await sofia_asks(runner)
    assert replies == ["Done: refunded."] and client.APPROVALS == []
