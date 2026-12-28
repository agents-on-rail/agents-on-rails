"""Refund rules nobody can get around: by splitting, by a wrong flag, or by an odd amount."""

from decimal import Decimal
from types import SimpleNamespace

import pytest
from google.adk.events import Event
from google.genai import types

from services import orders, payments
from tests.fakes import JPEG
from wendlow_support.callbacks import refund_limit_guard
from wendlow_support.tools import issue_refund, refund_partial_return

PHOTO = types.Part.from_bytes(data=JPEG, mime_type="image/jpeg")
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


def customer_wrote(ctx, text):
    said = types.Content(role="user", parts=[types.Part(text=text)])
    ctx.session.events.append(Event(author="user", content=said))
    return ctx


@pytest.mark.asyncio
async def test_the_customers_words_ask_for_a_photo_in_a_partial_return_too():
    ctx = customer_wrote(Ctx("ananya"), "One of my mugs arrived broken")
    result = await refund_partial_return(**MUG, reason="changed mind", tool_context=ctx)
    assert result["status"] == "needs_photo"


@pytest.mark.asyncio
async def test_one_item_cannot_be_returned_twice(monkeypatch):
    items = [
        {"sku": "PEBBLE-MUG", "name": "Pebble stoneware mug", "qty": 1, "price": "15.00"},
        {"sku": "LAMP", "name": "Lamp", "qty": 1, "price": "300.00"},
    ]
    order = {**orders.ORDERS["WH-10399"], "items": items}
    monkeypatch.setitem(orders.ORDERS, "WH-10399", order)
    monkeypatch.setattr(payments, "REFUNDS", [])
    first = await refund_partial_return(**MUG, reason="x", tool_context=Ctx("ananya", "e-1"))
    again = await refund_partial_return(**MUG, reason="x", tool_context=Ctx("ananya", "e-2"))
    assert first["status"] == "refunded" and again["status"] == "error"
    assert "Already refunded: 1 of the 1 bought" in again["message"]


@pytest.mark.asyncio
async def test_a_broken_mug_and_an_unwanted_one_are_two_refunds(monkeypatch):
    monkeypatch.setattr(payments, "REFUNDS", [])
    ctx = Ctx("ananya", photo=True)  # one message, so one run
    broken = await refund_partial_return(
        **{**MUG, "damaged": True}, reason="broken", tool_context=ctx
    )
    unwanted = await refund_partial_return(**MUG, reason="changed mind", tool_context=ctx)
    assert (broken["amount"], unwanted["amount"]) == ("13.50", "12.82")
    assert broken["refund_id"] != unwanted["refund_id"]


@pytest.mark.asyncio
async def test_another_spelling_of_the_item_code_is_the_same_item():
    all_five = {**MUG, "sku": " pebble-mug", "quantity": 5, "reason": "changed mind"}
    first = await refund_partial_return(**all_five, tool_context=Ctx("ananya", "e-1"))
    assert first["status"] == "refunded"
    one_more = {**MUG, "reason": "changed mind"}
    again = await refund_partial_return(**one_more, tool_context=Ctx("ananya", "e-2"))
    assert again["status"] == "error" and len(payments.REFUNDS) == 1


@pytest.mark.parametrize(
    "reason",
    [
        "changed my mind, nothing is missing",
        "not the wrong item, changed my mind",
        "I ordered the wrong item myself",
        "wrong size",
        "dismissing the restocking fee",
    ],
)
@pytest.mark.asyncio
async def test_a_reason_that_is_not_our_mistake_pays_nothing_and_asks_for_no_photo(reason):
    result = await issue_refund("WH-10399", "67.50", reason, Ctx("ananya"))
    assert result["status"] == "error" and "refund_partial_return" in result["message"]
    assert payments.REFUNDS == []


@pytest.mark.asyncio
async def test_our_mistake_is_refunded_in_full_without_a_photo():
    reason = "wrong item, and I no longer want it"
    result = await issue_refund("WH-10399", "27.00", reason, Ctx("ananya"))
    assert (result["status"], result["amount"]) == ("refunded", "27.00")


@pytest.mark.asyncio
async def test_a_damaged_item_is_never_charged_the_fee():
    ctx = Ctx("ananya", photo=True)
    result = await refund_partial_return(**MUG, reason="arrived broken", tool_context=ctx)
    assert result["status"] == "error" and payments.REFUNDS == []


@pytest.mark.asyncio
async def test_an_order_on_its_way_cannot_be_returned(monkeypatch):
    order = {**orders.ORDERS["WH-10399"], "status": "in transit", "delivered_days_ago": -3}
    monkeypatch.setitem(orders.ORDERS, "WH-10399", order)
    result = await refund_partial_return(**MUG, reason="changed mind", tool_context=Ctx("ananya"))
    assert result["status"] == "outside_window" and "Not delivered" in result["message"]


SOFA = {"order_id": "WH-10452", "sku": "CALDER-SOFA-3", "quantity": 1, "damaged": False}


@pytest.mark.parametrize(
    ("change", "earlier"), [({"damaged": "false"}, 0), ({}, "2184.05"), ({"quantity": 9}, "600")]
)
@pytest.mark.asyncio
async def test_nobody_is_asked_to_approve_what_cannot_be_paid(change, earlier):
    if earlier:
        payments.send_refund("WH-10452", Decimal(earlier), "changed mind", "before")
    ctx = Ctx("sofia")
    call = {**SOFA, **change, "reason": "changed mind"}
    result = await guarded(refund_partial_return, call, ctx)
    assert result["status"] == "error" and "pending_refund" not in ctx.state


@pytest.mark.asyncio
async def test_more_than_the_order_cost_goes_to_nobody():
    ctx = Ctx("ananya")
    args = {"order_id": "WH-10399", "amount": "5000", "reason": "wrong item"}
    assert (await guarded(issue_refund, args, ctx))["status"] == "error"
    assert "pending_refund" not in ctx.state


@pytest.mark.asyncio
async def test_two_items_with_the_same_refund_are_two_refunds(monkeypatch):
    items = [{"sku": s, "name": s, "qty": 1, "price": "15.00"} for s in ("PEBBLE-MUG", "BOWL")]
    monkeypatch.setitem(orders.ORDERS, "WH-10399", {**orders.ORDERS["WH-10399"], "items": items})
    ctx = Ctx("ananya")  # one message, so one run
    for sku in ("PEBBLE-MUG", "BOWL"):
        await refund_partial_return(**{**MUG, "sku": sku}, reason="changed mind", tool_context=ctx)
    assert [r["sku"] for r in payments.REFUNDS] == ["PEBBLE-MUG", "BOWL"]


@pytest.mark.asyncio
async def test_half_a_cent_is_paid_as_the_guard_counts_it():
    result = await issue_refund("WH-10388", "10.005", "wrong item", Ctx("ethan"))
    assert result["amount"] == "10.01"
