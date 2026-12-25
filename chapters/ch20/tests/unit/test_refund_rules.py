"""Refund rules nobody can get around: by splitting, by a wrong flag, or by an odd amount."""

from types import SimpleNamespace

import pytest
from google.genai import types

from services import orders, payments
from wendlow_support.callbacks import refund_limit_guard
from wendlow_support.tools import issue_refund, refund_partial_return

PHOTO = types.Part.from_bytes(data=b"\xff\xd8 photo", mime_type="image/jpeg")
MUG = {"order_id": "WH-10399", "sku": "PEBBLE-MUG", "quantity": 1, "damaged": False}


class Ctx(SimpleNamespace):
    """The parts of ToolContext the refund tools use. A new run has a new invocation_id."""

    def __init__(self, user_id, run="e-1", photo=False):
        session = SimpleNamespace(events=[])
        super().__init__(user_id=user_id, invocation_id=run, state={}, session=session, photo=photo)

    async def list_artifacts(self):
        return ["photo.jpg"] if self.photo else []

    async def load_artifact(self, name):
        return PHOTO


async def guarded(tool, args, ctx):
    """Call a refund tool the way ADK does: the guard first."""
    blocked = refund_limit_guard(SimpleNamespace(name=tool.__name__), args, ctx)
    return blocked or await tool(**args, tool_context=ctx)


@pytest.mark.asyncio
async def test_splitting_a_refund_does_not_avoid_the_limit():
    args = {"order_id": "WH-10452", "amount": "499.00", "reason": "cracked leg"}
    first = await guarded(issue_refund, args, Ctx("sofia", "e-1", photo=True))
    ctx = Ctx("sofia", "e-2", photo=True)
    second = await guarded(issue_refund, {**args, "order_id": "wh-10452 "}, ctx)
    assert (first["status"], second["status"]) == ("refunded", "blocked")
    assert ctx.state["pending_refund"]["already_refunded"] == "499.00"


@pytest.mark.asyncio
async def test_an_order_is_never_refunded_for_more_than_was_paid():
    args = {"order_id": "WH-10417", "reason": "wrong item sent"}
    assert (await issue_refund(amount="59.99", tool_context=Ctx("olivia"), **args))[
        "status"
    ] == "refunded"
    again = await issue_refund(amount="59.98", tool_context=Ctx("olivia", "e-2"), **args)
    assert again["status"] == "error" and len(payments.REFUNDS) == 1


@pytest.mark.asyncio
async def test_same_run_pays_once_and_a_new_run_pays_again():
    call = {**MUG, "reason": "changed mind"}
    first = await refund_partial_return(**call, tool_context=Ctx("ananya", "e-1"))
    retry = await refund_partial_return(**call, tool_context=Ctx("ananya", "e-1"))
    later = await refund_partial_return(**call, tool_context=Ctx("ananya", "e-2"))
    assert [r["refund_id"] for r in (first, retry, later)] == ["R-0001", "R-0001", "R-0002"]


@pytest.mark.asyncio
async def test_a_full_refund_retried_in_the_same_run_returns_the_first_one():
    args = {"order_id": "WH-10417", "reason": "wrong item sent", "tool_context": Ctx("olivia")}
    results = [await issue_refund(amount=a, **args) for a in ("59.99", "59.990")]
    assert [r["refund_id"] for r in results] == ["R-0001", "R-0001"]
    assert "request_id" not in results[0]


@pytest.mark.asyncio
async def test_damaged_items_need_a_photo_whatever_the_reason_says():
    call = {**MUG, "damaged": True, "reason": "changed mind"}
    assert (await refund_partial_return(**call, tool_context=Ctx("ananya")))[
        "status"
    ] == "needs_photo"
    paid = await refund_partial_return(**call, tool_context=Ctx("ananya", photo=True))
    assert paid["amount"] == "13.50"


@pytest.mark.asyncio
async def test_a_change_of_mind_cannot_skip_the_fee():
    result = await issue_refund("WH-10417", "59.99", "changed my mind", Ctx("olivia"))
    assert result["status"] == "error" and "refund_partial_return" in result["message"]
    assert payments.REFUNDS == []


@pytest.mark.parametrize("amount", ["NaN", "Infinity", "-1", "0"])
@pytest.mark.asyncio
async def test_odd_amounts_pay_nothing_and_never_crash(amount):
    args = {"order_id": "WH-10417", "amount": amount, "reason": "wrong item sent"}
    assert (await guarded(issue_refund, args, Ctx("olivia")))["status"] in {"blocked", "error"}
    assert (await issue_refund(**args, tool_context=Ctx("olivia")))["status"] == "error"
    assert payments.REFUNDS == []


@pytest.mark.asyncio
async def test_an_impossible_return_is_refused_without_asking_a_supervisor(monkeypatch):
    ctx = Ctx("ananya")
    wrong = {**MUG, "sku": "NO-SUCH-ITEM", "reason": "changed mind"}
    assert (await guarded(refund_partial_return, wrong, ctx))["status"] == "error"
    monkeypatch.setitem(orders.ORDERS["WH-10399"], "delivered_days_ago", 45)
    late = await guarded(refund_partial_return, {**MUG, "reason": "changed mind"}, ctx)
    assert late["status"] == "outside_window" and "pending_refund" not in ctx.state


@pytest.mark.parametrize("reason", ["changed mind", "cracked"])
@pytest.mark.asyncio
async def test_a_late_order_is_refused_before_a_photo_or_the_fee_comes_up(monkeypatch, reason):
    monkeypatch.setitem(orders.ORDERS["WH-10388"], "delivered_days_ago", 45)
    result = await issue_refund("WH-10388", "89.00", reason, Ctx("ethan"))
    assert result["status"] == "outside_window"
