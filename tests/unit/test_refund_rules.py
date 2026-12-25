"""Refund rules nobody can get around: by splitting, by asking twice, or by an odd amount."""

import inspect
from types import SimpleNamespace

import pytest

from services import payments
from wendlow_support.callbacks import refund_limit_guard
from wendlow_support.tools import issue_refund

SOFA = {"order_id": "WH-10452", "reason": "wrong item sent"}
BLENDER = {"order_id": "WH-10417", "reason": "wrong item sent"}
MUG = {"order_id": "WH-10399", "amount": "13.50", "reason": "wrong item sent"}


class Ctx(SimpleNamespace):
    """The parts of ToolContext the refund tool uses. A new run has a new invocation_id."""

    def __init__(self, user_id, run="e-1"):
        session = SimpleNamespace(events=[])
        super().__init__(user_id=user_id, invocation_id=run, state={}, session=session)


async def refund(args, ctx):
    """Call the refund tool the way ADK does: the guard first."""
    result = refund_limit_guard(SimpleNamespace(name="issue_refund"), args, ctx)
    result = result or issue_refund(**args, tool_context=ctx)
    return await result if inspect.isawaitable(result) else result


@pytest.mark.asyncio
async def test_splitting_a_refund_does_not_avoid_the_limit():
    first = await refund({**SOFA, "amount": "499.00"}, Ctx("sofia", "e-1"))
    ctx = Ctx("sofia", "e-2")
    second = await refund({**SOFA, "order_id": "wh-10452 ", "amount": "499.00"}, ctx)
    assert (first["status"], second["status"]) == ("refunded", "blocked")
    assert ctx.state["pending_refund"]["already_refunded"] == "499.00"


@pytest.mark.asyncio
async def test_an_order_is_never_refunded_for_more_than_was_paid():
    first = await refund({**BLENDER, "amount": "59.99"}, Ctx("olivia", "e-1"))
    again = await refund({**BLENDER, "amount": "59.98"}, Ctx("olivia", "e-2"))
    assert (first["status"], again["status"]) == ("refunded", "error")
    assert len(payments.REFUNDS) == 1


@pytest.mark.asyncio
async def test_same_run_pays_once_and_a_new_run_pays_again():
    results = [await refund(MUG, Ctx("ananya", run)) for run in ("e-1", "e-1", "e-2")]
    assert [r["refund_id"] for r in results] == ["R-0001", "R-0001", "R-0002"]
    assert "request_id" not in results[0]


@pytest.mark.parametrize("amount", ["NaN", "Infinity", "-1", "0"])
@pytest.mark.asyncio
async def test_odd_amounts_pay_nothing_and_never_crash(amount):
    args = {**BLENDER, "amount": amount}
    assert (await refund(args, Ctx("olivia")))["status"] in {"blocked", "error"}
    assert payments.REFUNDS == []
