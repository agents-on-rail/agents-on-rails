"""Chapter 9: refunds that arrive together, and damage the model's reason leaves out."""

import asyncio
from types import SimpleNamespace

import pytest
from google.adk.events import Event
from google.genai import types

from services import payments
from tests.fakes import JPEG
from wendlow_support.callbacks import refund_limit_guard
from wendlow_support.tools import issue_refund


class SlowCtx(SimpleNamespace):
    """A ToolContext whose photos take time to load, as they do from disk or Cloud Storage."""

    def __init__(self, user_id, said, photo=True, run="e-1"):
        content = types.Content(role="user", parts=[types.Part(text=said)])
        session = SimpleNamespace(events=[Event(author="user", content=content)])
        super().__init__(user_id=user_id, invocation_id=run, state={}, session=session, photo=photo)

    async def list_artifacts(self):
        await asyncio.sleep(0.01)
        return ["photo.jpg"] if self.photo else []

    async def load_artifact(self, name):
        await asyncio.sleep(0.01)
        return types.Part.from_bytes(data=JPEG, mime_type="image/jpeg")


async def guarded(args, ctx):
    """Call the refund tool the way ADK does: the guard first."""
    blocked = refund_limit_guard(SimpleNamespace(name="issue_refund"), args, ctx)
    return blocked or await issue_refund(**args, tool_context=ctx)


@pytest.mark.parametrize("same_run", [True, False])
@pytest.mark.asyncio
async def test_refunds_that_arrive_together_cannot_pass_the_limit(same_run):
    calls = []
    for i in range(4):
        args = {"order_id": "WH-10452", "amount": f"490.0{i}", "reason": "cracked leg"}
        ctx = SlowCtx("sofia", "The leg is cracked", run="e-1" if same_run else f"e-{i}")
        calls.append(guarded(args, ctx))
    results = await asyncio.gather(*calls)
    assert sorted(r["status"] for r in results) == ["error", "error", "error", "refunded"]
    assert len(payments.REFUNDS) == 1


@pytest.mark.asyncio
async def test_the_customers_words_ask_for_the_photo_whatever_the_reason_says():
    args = {"order_id": "WH-10417", "amount": "59.99", "reason": "wrong item sent"}
    said = "My blender arrived broken. I'd like a refund."
    assert (await guarded(args, SlowCtx("olivia", said, photo=False)))["status"] == "needs_photo"
    assert payments.REFUNDS == []
    assert (await guarded(args, SlowCtx("olivia", said)))["status"] == "refunded"
