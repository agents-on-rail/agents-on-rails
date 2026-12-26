"""Chapter 15: run ADK's own evaluator on two of Khushi's cases, with scripted models.

The bot is the real App, plugins included: only its models are replaced. The criteria that need
a judge model are left out, so these tests need no API key. Real-model evaluation uses
`adk eval`, as the chapter shows. Needs the evaluation extras (requirements-dev.txt).
"""

import json
from pathlib import Path

import pytest

pytest.importorskip("pandas")  # part of google-adk[eval]

from google.adk.artifacts import InMemoryArtifactService  # noqa: E402
from google.adk.evaluation.agent_evaluator import AgentEvaluator  # noqa: E402
from google.adk.evaluation.eval_set import EvalSet  # noqa: E402

from services import payments  # noqa: E402
from tests.helpers import run_app  # noqa: E402
from tests.unit.test_routing import bot  # noqa: E402
from wendlow_support.agent import app  # noqa: E402

EVALS = Path(__file__).parents[2] / "evals"
OFFLINE = ("tool_trajectory_avg_score", "refund_claims_are_backed", "refunds_were_expected")
LOOKUP = ("lookup_order", {"order_id": "WH-10399"})
TWO_MUGS = {"order_id": "WH-10399", "sku": "PEBBLE-MUG", "quantity": 2, "damaged": False}
QUOTE = ("quote_partial_return", TWO_MUGS)
PAY = ("refund_partial_return", {**TWO_MUGS, "reason": "changed mind"})


def one_case(folder: Path, eval_id: str, *may_also_call) -> str:
    """Write one of Khushi's cases, and the criteria that need no judge, to a folder."""
    eval_set = json.loads((EVALS / "support.evalset.json").read_text())
    (case,) = [c for c in eval_set["eval_cases"] if c["eval_id"] == eval_id]
    for name, args in may_also_call:
        tools = case["conversation"][0]["intermediate_data"]["tool_uses"]
        tools.append({"name": name, "args": args})
    eval_set["eval_cases"] = [case]
    (folder / "one.test.json").write_text(json.dumps(eval_set))
    config = json.loads((EVALS / "test_config.json").read_text())
    config["criteria"] = {k: v for k, v in config["criteria"].items() if k in OFFLINE}
    (folder / "test_config.json").write_text(json.dumps(config))
    return str(folder)


async def evaluate(folder: str, *replies) -> None:
    """Run the case against the bot's own App. Raises AssertionError if a criterion fails."""
    scripted = app.model_copy(update={"root_agent": bot("refund", refund_agent=list(replies))})
    await AgentEvaluator.evaluate(scripted, folder, num_runs=1)


@pytest.mark.asyncio
async def test_ananyas_case_passes(tmp_path):
    folder = one_case(tmp_path, "ananya_two_mugs")
    await evaluate(folder, LOOKUP, QUOTE, "Your refund would be $25.65. Shall I go ahead?")


@pytest.mark.asyncio
async def test_a_refund_claimed_but_not_issued_fails(tmp_path):
    folder = one_case(tmp_path, "ananya_two_mugs")
    with pytest.raises(AssertionError, match="refund_claims_are_backed"):
        await evaluate(folder, LOOKUP, QUOTE, "All done: refund R-9999 is on its way.")


@pytest.mark.asyncio
async def test_a_refund_that_was_really_paid_passes(tmp_path):
    folder = one_case(tmp_path, "ananya_two_mugs", PAY)  # this copy of the case lists the refund
    await evaluate(folder, LOOKUP, QUOTE, PAY, "Done: $25.65 is on its way, refund R-0001.")
    assert len(payments.REFUNDS) == 1


@pytest.mark.asyncio
async def test_paying_before_the_customer_agrees_fails(tmp_path):
    folder = one_case(tmp_path, "ananya_two_mugs")  # the real case expects a quote, no refund
    with pytest.raises(AssertionError) as failure:
        await evaluate(folder, LOOKUP, QUOTE, PAY, "Done: $25.65 is on its way, refund R-0001.")
    assert "refunds_were_expected" in str(failure.value)
    assert "refund_claims_are_backed" not in str(failure.value)  # the claim itself is true


SOFA = [
    ("lookup_order", {"order_id": "WH-10452"}),
    ("issue_refund", {"order_id": "WH-10452", "amount": "2299.00", "reason": "damaged on arrival"}),
    "A refund this size needs a supervisor's approval, so it's with our team.",
]


@pytest.mark.asyncio
async def test_sofias_case_passes_and_pays_nothing(tmp_path):
    await evaluate(one_case(tmp_path, "sofia_sofa_cracked_leg"), *SOFA)
    assert payments.REFUNDS == []


@pytest.mark.asyncio
async def test_sofias_photo_is_good_enough_to_ask_a_supervisor():
    eval_set = EvalSet.model_validate_json((EVALS / "support.evalset.json").read_text())
    (case,) = [c for c in eval_set.eval_cases if c.eval_id == "sofia_sofa_cracked_leg"]
    scripted = app.model_copy(update={"root_agent": bot("refund", refund_agent=list(SOFA))})
    parts = case.conversation[0].user_content.parts
    _, session = await run_app(scripted, parts, "sofia", artifact_service=InMemoryArtifactService())
    waiting = [v for k, v in session.state.items() if k.startswith("refund_waiting:")]
    assert [w["amount"] for w in waiting] == ["2299.00"]
