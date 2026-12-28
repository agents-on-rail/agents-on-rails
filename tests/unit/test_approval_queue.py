"""Chapter 14: the supervisors' queue, and what happens while a refund waits."""

import asyncio
from decimal import Decimal

import pytest
from google.adk.sessions.sqlite_session_service import SqliteSessionService

from services import orders, payments, tickets
from tests.fakes import ScriptedLlm
from tests.unit.test_approval import (
    NO,
    SOFA,
    YES,
    answer_directly,
    blocked_then_told,
    runner_with,
    sofia_asks,
    state_of,
)
from wendlow_support import client, tools
from wendlow_support.summaries import SafeSummarizer

CANCEL = ("cancel_refund_request", {"order_id": "wh-10452"})
DESK = {"order_id": "WH-20000", "amount": "800.00", "reason": "wrong item sent"}


@pytest.fixture
def a_desk_too(monkeypatch):
    desk = {"sku": "DESK", "name": "Desk", "qty": 1, "price": "800.00"}
    monkeypatch.setitem(orders.ORDERS, "WH-20000", {**orders.ORDERS["WH-10452"], "items": [desk]})


async def chat(replies, messages):
    """Sofía's first message is always "Refund my sofa WH-10452"; then these."""
    runner = runner_with(replies)
    session, _ = await sofia_asks(runner)
    return runner, session, [await client.ask(runner, "sofia", session.id, m) for m in messages]


# One question for each refund


@pytest.mark.asyncio
async def test_writing_again_does_not_ask_the_supervisor_twice():
    again = {**SOFA, "order_id": " wh-10452 ", "amount": "2299", "reason": "cracked, hurry"}
    replies = [*blocked_then_told(), "Still waiting.", ("issue_refund", again), "It's with them."]
    runner, _, said = await chat(replies, ["Any news?", "Refund it now"])
    assert said == [["Still waiting."], ["It's with them."]] and len(client.APPROVALS) == 1
    said = await client.decide(runner, client.APPROVALS[0], YES)
    assert "$2,299.00 is approved" in said[0] and len(payments.REFUNDS) == 1


@pytest.mark.asyncio
async def test_each_decision_settles_the_refund_it_was_shown(a_desk_too):
    replies = [*blocked_then_told(), ("issue_refund", DESK), "Passed on too."]
    runner, _, _ = await chat(replies, ["And my desk"])
    first, second = client.APPROVALS
    assert "$2,299.00" in first["message"] and "$800.00" in second["message"]
    assert "$2,299.00 is approved" in (await client.decide(runner, first, YES))[0]
    assert "$800.00 is approved" in (await client.decide(runner, second, YES))[0]
    assert [r["order_id"] for r in payments.REFUNDS] == ["WH-10452", "WH-20000"]


@pytest.mark.asyncio
async def test_a_second_refund_stopped_in_one_message_is_not_lost_silently(a_desk_too):
    model = [("issue_refund", SOFA), ("issue_refund", DESK), "One passed on; send the other."]
    runner, _, _ = await chat([*model, ("issue_refund", DESK), "Passed on."], ["The desk"])
    assert ["$2,299.00" in client.APPROVALS[0]["message"], len(client.APPROVALS)] == [True, 2]
    for item in list(client.APPROVALS):
        await client.decide(runner, item, YES)
    assert [r["amount"] for r in payments.REFUNDS] == ["2299.00", "800.00"]


@pytest.mark.asyncio
async def test_two_refunds_asked_for_at_the_same_moment_can_both_be_settled(a_desk_too):
    runner = runner_with(["Hello.", *blocked_then_told(), ("issue_refund", DESK), "Passed on."])
    session, _ = await sofia_asks(runner)
    await asyncio.gather(
        client.ask(runner, "sofia", session.id, "Refund my sofa WH-10452"),
        client.ask(runner, "sofia", session.id, "And my desk"),
    )
    assert len(client.APPROVALS) == 2
    for item in list(client.APPROVALS):
        assert "could not approve" in (await client.decide(runner, item, NO))[0]


@pytest.mark.asyncio
async def test_a_second_refund_after_an_approval_needs_its_own_approval():
    call = blocked_then_told(amount="600.00")
    runner = runner_with([*call, *call])
    session, _ = await sofia_asks(runner)
    await client.decide(runner, client.APPROVALS[0], YES)
    await client.ask(runner, "sofia", session.id, "Another $600, please")
    assert len(client.APPROVALS) == 1 and len(payments.REFUNDS) == 1


@pytest.mark.asyncio
async def test_a_request_that_was_declined_before_says_so():
    runner = runner_with([*blocked_then_told(), *blocked_then_told()])
    session, _ = await sofia_asks(runner)
    assert "decided_before" not in client.APPROVALS[0]["payload"]
    await client.decide(runner, client.APPROVALS[0], NO)
    await client.ask(runner, "sofia", session.id, "Please try again")
    before = client.APPROVALS[0]["payload"]["decided_before"]
    assert before["approved"] is False and before["note"] == NO["note"]


@pytest.mark.asyncio
async def test_two_amounts_on_one_order_are_two_questions():
    replies = [*blocked_then_told(amount="600.00"), *blocked_then_told(amount="700.00")]
    await chat(replies, ["Make that $700"])
    assert [i["payload"]["amount"] for i in client.APPROVALS] == ["600.00", "700.00"]


@pytest.mark.asyncio
async def test_customers_who_write_again_keep_their_place_in_the_queue():
    runner = runner_with([*blocked_then_told(), *blocked_then_told(), "Still waiting."])
    first, _ = await sofia_asks(runner)
    mine = list(client.APPROVALS)
    await sofia_asks(runner)  # another conversation: this empties the queue first
    client.APPROVALS[:0] = mine
    queue = list(client.APPROVALS)
    assert len(queue) == 2
    await client.ask(runner, "sofia", first.id, "Any news?")
    assert client.APPROVALS == queue
    await client.decide(runner, queue[0], NO)
    assert client.APPROVALS == queue[1:]


# Only what can be paid


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "change",
    [{"amount": "2,299.00"}, {"amount": None}, {"amount": "lots"}, {"reason": "changed my mind"}],
)
async def test_nobody_is_asked_to_approve_what_cannot_be_paid(change):
    runner = runner_with(blocked_then_told(**change))
    session, _ = await sofia_asks(runner)
    assert client.APPROVALS == [] and not (await state_of(runner, session)).get("pending_refund")


@pytest.mark.asyncio
async def test_damage_needs_its_photo_before_a_supervisor_is_asked():
    sofa = {"order_id": "WH-10452", "sku": "CALDER-SOFA-3", "quantity": 1}
    call = ("refund_partial_return", {**sofa, "damaged": True, "reason": "cracked"})
    for replies in (blocked_then_told(), [call, "Please send a photo."]):
        await sofia_asks(runner_with(replies), photo=False)
        assert client.APPROVALS == []


@pytest.mark.asyncio
@pytest.mark.parametrize("problem", ["returned before", "no reason"])
async def test_a_return_that_cannot_be_paid_goes_to_nobody(problem, monkeypatch):
    items = [{"sku": s, "name": s, "qty": 1, "price": "800.00"} for s in ("DESK", "BED")]
    monkeypatch.setitem(orders.ORDERS, "WH-20000", {**orders.ORDERS["WH-10452"], "items": items})
    args = {"order_id": "WH-20000", "sku": "DESK", "quantity": 1, "damaged": False}
    if problem == "returned before":
        desk = {"sku": "DESK", "quantity": 1, "damaged": False}
        payments.send_refund("WH-20000", Decimal("760.00"), "changed mind", "before", **desk)
        args["reason"] = "changed mind"
    runner = runner_with([("refund_partial_return", args), "I can't refund that."])
    session, _ = await sofia_asks(runner)
    assert client.APPROVALS == [] and not (await state_of(runner, session)).get("pending_refund")


# While it waits


@pytest.mark.asyncio
async def test_a_canceled_request_leaves_the_queue_and_can_no_longer_be_approved():
    runner = runner_with([*blocked_then_told(), CANCEL, "It's canceled."])
    session, _ = await sofia_asks(runner)
    item = client.APPROVALS[0]
    await client.ask(runner, "sofia", session.id, "Cancel it. I'll keep the sofa.")
    assert client.APPROVALS == []
    with pytest.raises(LookupError):
        await client.decide(runner, item, YES)
    replies = await answer_directly(runner, item, YES)  # even around the client
    assert "was canceled" in replies[0] and payments.REFUNDS == []


@pytest.mark.asyncio
async def test_canceling_leaves_other_orders_and_can_be_followed_by_a_new_request(a_desk_too):
    replies = [*blocked_then_told(), ("issue_refund", DESK), "Passed on.", CANCEL, "Canceled."]
    asked = ["And my desk", "Keep the sofa", "Sorry, do refund the sofa"]
    runner, _, _ = await chat([*replies, *blocked_then_told()], asked)
    assert [i["payload"]["order_id"] for i in client.APPROVALS] == ["WH-20000", "WH-10452"]
    await client.decide(runner, client.APPROVALS[1], YES)
    assert [r["order_id"] for r in payments.REFUNDS] == ["WH-10452"]


@pytest.mark.asyncio
async def test_with_nothing_waiting_there_is_nothing_to_cancel():
    runner = runner_with([CANCEL, "There was nothing to cancel."])
    session, _ = await sofia_asks(runner)
    events = (
        await runner.session_service.get_session(
            app_name=client.app.name, user_id="sofia", session_id=session.id
        )
    ).events
    [result] = [r.response for e in events for r in e.get_function_responses()]
    assert result["status"] == "error" and "nothing to cancel" in result["message"]


@pytest.mark.asyncio
async def test_the_bot_knows_what_is_waiting_and_what_was_decided():
    runner = runner_with([*blocked_then_told(), "Still waiting.", "It was declined."])
    session, _ = await sofia_asks(runner)
    await client.ask(runner, "sofia", session.id, "Any news?")
    agent = next(n for n in runner.app.root_agent.graph.nodes if n.name == "refund_agent")
    prompt = agent.model.requests[-1].config.system_instruction
    assert "$2,299.00 on order WH-10452 is waiting for a supervisor" in prompt
    await client.decide(runner, client.APPROVALS[0], NO)
    await client.ask(runner, "sofia", session.id, "Any news now?")
    prompt = agent.model.requests[-1].config.system_instruction
    assert 'on order WH-10452: "Our team has reviewed' in prompt
    assert "is waiting for a supervisor" not in prompt
    assert NO["note"] not in prompt  # Khushi's note is for the team


@pytest.mark.asyncio
async def test_a_waiting_refund_already_has_a_ticket_and_keeps_it():
    tickets.TICKETS.clear()
    runner = runner_with([*blocked_then_told(), "We open at nine."])
    session, _ = await sofia_asks(runner)
    assert tickets.TICKETS[0]["summary"].startswith("I've passed this")
    await client.ask(runner, "sofia", session.id, "When do you open?")
    await client.decide(runner, client.APPROVALS[0], YES)
    asked = [t["request"] for t in tickets.TICKETS]
    assert asked == ["Refund my sofa WH-10452", "When do you open?"]
    assert "is approved" in tickets.TICKETS[0]["summary"]
    assert tickets.TICKETS[0]["decision"]["supervisor"] == "khushi"
    assert "decision" not in tickets.TICKETS[1]


# When something goes wrong


@pytest.mark.asyncio
async def test_an_approval_that_could_not_be_paid_is_still_waiting(monkeypatch):
    def down(*args, **kwargs):
        raise ConnectionError("payments are down")

    async def no_storage(*args):
        return dict(tools.NO_STORAGE)

    runner = runner_with(blocked_then_told())
    await sofia_asks(runner)
    for place, name, broken in (
        (payments, "send_refund", down),
        (tools, "_photo_problem", no_storage),
    ):
        with monkeypatch.context() as patch:
            patch.setattr(place, name, broken)
            await client.decide(runner, client.APPROVALS[0], YES)
        assert payments.REFUNDS == [] and len(client.APPROVALS) == 1
    said = await client.decide(runner, client.APPROVALS[0], YES)
    assert "is approved (R-0001)" in said[0] and client.APPROVALS == []


@pytest.mark.asyncio
async def test_a_refund_already_paid_cannot_be_declined():
    runner = runner_with(blocked_then_told())
    await sofia_asks(runner)
    item = client.APPROVALS[0]  # approved, paid, and cut off before the answer was saved
    key = tools.request_key(item["invocation_id"], "WH-10452", Decimal("2299.00"), {})
    payments.send_refund("WH-10452", Decimal("2299.00"), "cracked", key)
    assert "is approved (R-0001)" in (await client.decide(runner, item, NO))[0]
    assert len(payments.REFUNDS) == 1


@pytest.mark.asyncio
async def test_a_second_answer_is_reported_and_changes_nothing():
    runner = runner_with(blocked_then_told())
    await sofia_asks(runner)
    item = client.APPROVALS[0]
    await client.decide(runner, item, NO)
    with pytest.raises(LookupError):
        await client.decide(runner, item, YES)
    assert payments.REFUNDS == []


@pytest.mark.asyncio
async def test_two_answers_at_the_same_moment_count_once_and_the_second_gets_an_error():
    runner = runner_with(blocked_then_told())
    await sofia_asks(runner)
    item = client.APPROVALS[0]
    answers = (client.decide(runner, item, YES), client.decide(runner, item, NO))
    first, second = await asyncio.gather(*answers, return_exceptions=True)
    assert "is approved (R-0001)" in first[0] and isinstance(second, LookupError)


@pytest.mark.asyncio
async def test_a_refund_left_by_a_stopped_run_is_not_asked_about_later():
    runner = runner_with(["You have 30 days."])
    who = {"app_name": client.app.name, "user_id": "sofia"}
    left = {"tool": "issue_refund", "args": SOFA, "order_id": "WH-10452", "amount": "2299.00"}
    session = await runner.session_service.create_session(**who, state={"pending_refund": left})
    client.APPROVALS.clear()
    said = await client.ask(runner, "sofia", session.id, "How long do I have to return it?")
    assert said == ["You have 30 days."] and client.APPROVALS == []


@pytest.mark.asyncio
async def test_the_supervisors_note_is_left_out_of_the_summary():
    runner = runner_with([*blocked_then_told(), *blocked_then_told()])
    session, _ = await sofia_asks(runner)
    await client.decide(runner, client.APPROVALS[0], NO)
    await client.ask(runner, "sofia", session.id, "Please try again")  # she's shown the first note
    who = {"app_name": client.app.name, "user_id": "sofia", "session_id": session.id}
    events = (await runner.session_service.get_session(**who)).events
    assert NO["note"] in str(events)
    model = ScriptedLlm(replies=["A summary."], requests=[])
    assert await SafeSummarizer(llm=model).maybe_summarize_events(events=events)
    asked = str(model.requests)
    assert "Please try again" in asked and "could not approve" in asked
    assert NO["note"] not in asked


@pytest.mark.asyncio
async def test_a_queue_lost_in_a_restart_is_filled_again(tmp_path):
    runner = runner_with(blocked_then_told(), SqliteSessionService(str(tmp_path / "s.db")))
    session, _ = await sofia_asks(runner)
    client.APPROVALS.clear()
    sessions = SqliteSessionService(str(tmp_path / "s.db"))  # a new process, the same database
    after = runner_with(["Still waiting."], sessions)
    after.artifact_service = runner.artifact_service
    await client.ask(after, "sofia", session.id, "Any news?")
    assert "is approved" in (await client.decide(after, client.APPROVALS[0], YES))[0]


@pytest.mark.asyncio
async def test_a_failed_run_leaves_no_refund_pending(monkeypatch):
    # The guard stops the refund, then the run is cut off before a supervisor is asked.
    monkeypatch.setattr(client, "RUN_CONFIG", client.RunConfig(max_llm_calls=2))
    runner = runner_with(blocked_then_told())
    session, replies = await sofia_asks(runner)
    assert "passed to our team" in replies[0]
    assert (await state_of(runner, session))["pending_refund"] is None and client.APPROVALS == []
