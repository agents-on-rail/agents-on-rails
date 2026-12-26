"""Chapter 14: a refund the guard stopped waits for a supervisor, then is carried out or not.

These tests run the bot's own App, with only the models replaced by scripts.
"""

from decimal import Decimal

import pytest
from google.adk import Runner
from google.adk.artifacts import InMemoryArtifactService
from google.adk.sessions import InMemorySessionService
from google.genai import types
from pydantic import ValidationError

from services import payments, tickets
from tests.unit.test_routing import bot
from wendlow_support import client
from wendlow_support.agent import app

# As in the story: a leg cracked in transit, and Sofía attaches a photo.
SOFA = {"order_id": "WH-10452", "amount": "2299.00", "reason": "arrived with a cracked leg"}
PHOTO = types.Part.from_bytes(data=b"\xff\xd8\xff\xe0 a photo", mime_type="image/jpeg")
YES = {"approved": True, "supervisor": "khushi"}
NO = {"approved": False, "supervisor": "khushi", "note": "The photo shows another sofa"}


def runner_with(refund_replies, sessions=None) -> Runner:
    root = bot(*["refund"] * 9, refund_agent=list(refund_replies))
    settings = {"root_agent": root, "events_compaction_config": None}
    return Runner(
        app=app.model_copy(update=settings),
        session_service=sessions or InMemorySessionService(),
        artifact_service=InMemoryArtifactService(),
    )


async def sofia_asks(runner, photo=True):
    client.APPROVALS.clear()
    who = {"app_name": app.name, "user_id": "sofia"}
    session = await runner.session_service.create_session(**who)
    if photo:
        await runner.artifact_service.save_artifact(
            **who, session_id=session.id, filename="cracked-sofa-leg.jpg", artifact=PHOTO
        )
    replies = await client.ask(runner, "sofia", session.id, "Refund my sofa WH-10452")
    return session, replies


async def state_of(runner, session) -> dict:
    who = {"app_name": app.name, "user_id": session.user_id, "session_id": session.id}
    return (await runner.session_service.get_session(**who)).state


def blocked_then_told(**changes):
    return [("issue_refund", {**SOFA, **changes}), "I've passed this to our team for approval."]


@pytest.mark.asyncio
async def test_large_refund_waits_for_a_supervisor():
    runner = runner_with(blocked_then_told())
    _, replies = await sofia_asks(runner)
    assert replies == ["I've passed this to our team for approval."]
    [item] = client.APPROVALS
    assert item["message"] == "Approve a refund of $2,299.00 on order WH-10452?"
    assert item["payload"]["amount"] == "2299.00"
    assert item["payload"]["customer"] == "Sofía Martín"
    assert item["payload"]["customer_wrote"] == "Refund my sofa WH-10452"
    assert payments.REFUNDS == []  # nothing paid while waiting


@pytest.mark.asyncio
async def test_supervisor_approves_and_the_refund_is_issued():
    runner = runner_with(blocked_then_told())
    session, _ = await sofia_asks(runner)
    decision = {**YES, "note": "Photo seen"}
    replies = await client.decide(runner, client.APPROVALS[0], decision)
    assert replies == ["Good news: your refund of $2,299.00 is approved (R-0001)."]
    state = await state_of(runner, session)
    record = state["last_refund_decision"]
    assert (record["order_id"], record["amount"]) == ("WH-10452", "2299.00")
    assert decision.items() <= record["decision"].items() and record["decision"]["decided_at"]
    assert record["outcome"]["refund_id"] == "R-0001"
    assert state["pending_refund"] is None and client.APPROVALS == []
    assert not [k for k, v in state.items() if k.startswith("refund_waiting:") and v]
    assert "approved_total" not in str(state)  # the raised limit ends with the run


@pytest.mark.asyncio
async def test_supervisor_declines_and_nothing_is_paid():
    tickets.TICKETS.clear()
    runner = runner_with(blocked_then_told())
    session, _ = await sofia_asks(runner)
    replies = await client.decide(runner, client.APPROVALS[0], NO)
    assert "could not approve" in replies[0] and payments.REFUNDS == []
    assert (await state_of(runner, session))["last_refund_decision"]["outcome"] == "declined"
    [ticket] = tickets.TICKETS  # whoever emails Sofía finds the reason here, and she doesn't
    assert ticket["decision"]["note"] == NO["note"] and NO["note"] not in replies[0]


@pytest.mark.asyncio
@pytest.mark.parametrize("name", ["sofia", "ethan", "kushi", ""])
async def test_only_a_supervisor_can_decide(name):
    runner = runner_with(blocked_then_told())
    await sofia_asks(runner)
    with pytest.raises(PermissionError):  # refused before it is sent
        await client.decide(runner, client.APPROVALS[0], {**YES, "supervisor": name})
    assert payments.REFUNDS == []
    replies = await client.decide(runner, client.APPROVALS[0], YES)
    assert "is approved (R-" in replies[0]  # so the refund can still be settled


@pytest.mark.asyncio
@pytest.mark.parametrize("signed", ["sofia", " Sofia "])
async def test_a_supervisor_cannot_approve_their_own_refund(monkeypatch, signed):
    monkeypatch.setattr("wendlow_support.approval.SUPERVISORS", {"khushi", "sofia"})
    runner = runner_with(blocked_then_told())
    await sofia_asks(runner)
    with pytest.raises(PermissionError):
        await client.decide(runner, client.APPROVALS[0], {**YES, "supervisor": signed})
    assert payments.REFUNDS == []


@pytest.mark.asyncio
@pytest.mark.parametrize("name", ["sofia", "ethan"])
async def test_a_decision_that_goes_around_the_client_is_checked_too(name):
    # ADK Web sends its form straight to the run, so settle_refund has to check it.
    runner = runner_with(blocked_then_told())
    session, _ = await sofia_asks(runner)
    replies = await answer_directly(runner, client.APPROVALS[0], {**YES, "supervisor": name})
    assert "didn't come from someone who can make it" in replies[0]
    assert payments.REFUNDS == []
    assert (await state_of(runner, session))["last_refund_decision"]["outcome"] == "invalid"


async def answer_directly(runner, item, response) -> list[str]:
    name, run_id = "adk_request_input", item["invocation_id"]
    answer = types.FunctionResponse(id=item["call_id"], name=name, response=response)
    message = types.Content(role="user", parts=[types.Part(function_response=answer)])
    return await client._run(runner, item["user_id"], item["session_id"], message, run_id=run_id)


@pytest.mark.asyncio
@pytest.mark.parametrize("nonsense", [{"ok": "sure"}, {"supervisor": "khushi"}])
async def test_nonsense_decision_is_refused(nonsense):
    runner = runner_with(blocked_then_told())
    await sofia_asks(runner)
    with pytest.raises(ValidationError):  # refused before it is sent
        await client.decide(runner, client.APPROVALS[0], nonsense)
    replies = await client.decide(runner, client.APPROVALS[0], YES)
    assert "is approved (R-" in replies[0]


@pytest.mark.asyncio
async def test_small_refund_needs_no_supervisor():
    runner = runner_with([("issue_refund", {**SOFA, "amount": "100.00"}), "Done: refunded."])
    _, replies = await sofia_asks(runner)
    assert replies == ["Done: refunded."] and client.APPROVALS == []


@pytest.mark.asyncio
async def test_a_supervisor_may_type_their_name_in_any_case():
    runner = runner_with(blocked_then_told())
    await sofia_asks(runner)
    replies = await client.decide(runner, client.APPROVALS[0], {**YES, "supervisor": " Khushi "})
    assert "is approved (R-" in replies[0]


@pytest.mark.asyncio
async def test_an_extra_argument_from_the_model_does_not_stop_an_approved_refund():
    runner = runner_with(blocked_then_told(currency="USD"))
    await sofia_asks(runner)
    replies = await client.decide(runner, client.APPROVALS[0], YES)
    assert "is approved (R-" in replies[0]


@pytest.mark.asyncio
async def test_an_approval_covers_only_the_total_the_supervisor_was_shown():
    runner = runner_with(blocked_then_told(amount="600.00"))
    await sofia_asks(runner)
    payments.send_refund("WH-10452", Decimal("490.00"), "another chat", "other-run")
    replies = await client.decide(runner, client.APPROVALS[0], YES)
    assert "could not be issued" in replies[0] and len(payments.REFUNDS) == 1


@pytest.mark.asyncio
async def test_an_approval_counts_what_was_refunded_before_it():
    payments.send_refund("WH-10452", Decimal("300.00"), "earlier", "other-run")
    runner = runner_with(blocked_then_told(amount="600.00"))
    await sofia_asks(runner)
    assert client.APPROVALS[0]["payload"]["already_refunded"] == "300.00"
    replies = await client.decide(runner, client.APPROVALS[0], YES)
    assert "$600.00 is approved" in replies[0]


@pytest.mark.asyncio
async def test_an_approved_return_pays_through_its_own_tool():
    sofa = {"order_id": "WH-10452", "sku": "CALDER-SOFA-3", "quantity": 1}
    call = {**sofa, "damaged": False, "reason": "changed mind"}
    runner = runner_with([("refund_partial_return", call), "Passed on."])
    await sofia_asks(runner)
    replies = await client.decide(runner, client.APPROVALS[0], YES)
    assert "$2,184.05 is approved" in replies[0]  # less the 5% restocking fee
    assert payments.REFUNDS[0]["sku"] == "CALDER-SOFA-3"


@pytest.mark.asyncio
async def test_what_the_supervisor_sees_is_what_is_paid():
    runner = runner_with(blocked_then_told(amount="500.005"))
    await sofia_asks(runner)
    assert "$500.01" in client.APPROVALS[0]["message"]
    replies = await client.decide(runner, client.APPROVALS[0], YES)
    assert "$500.01" in replies[0] and payments.REFUNDS[0]["amount"] == "500.01"
