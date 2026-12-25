"""Chapter 15: run ADK's own evaluator on one of Khushi's cases, with scripted models.

Needs the evaluation extras (requirements-dev.txt installs them). Real-model evaluation
uses `adk eval`, as the chapter shows; this test checks the eval set, the config and the
custom metric work together, with no API key.
"""

import json
from pathlib import Path

import pytest

pytest.importorskip("pandas")  # part of google-adk[eval]

from google.adk import Workflow  # noqa: E402
from google.adk.apps import App  # noqa: E402
from google.adk.evaluation.agent_evaluator import AgentEvaluator  # noqa: E402
from google.adk.workflow import DEFAULT_ROUTE  # noqa: E402

from tests.fakes import ScriptedLlm  # noqa: E402
from wendlow_support import agents  # noqa: E402
from wendlow_support.nodes import identify_customer, log_ticket, route_request  # noqa: E402

EVALS = Path(__file__).parents[2] / "evals"
TWO_MUGS = {"order_id": "WH-10399", "sku": "PEBBLE-MUG", "quantity": 2, "damaged": False}


def scripted(agent, *replies):
    return agent.model_copy(update={"model": ScriptedLlm(replies=list(replies))})


def ananya_bot(final_reply: str) -> App:
    classifier = scripted(agents.classifier, '{"category": "refund"}')
    refund = scripted(
        agents.refund_agent,
        ("lookup_order", {"order_id": "WH-10399"}),
        ("quote_partial_return", TWO_MUGS),
        final_reply,
    )
    wf = Workflow(
        name="wendlow_support",
        edges=[
            ("START", identify_customer, classifier, route_request, {DEFAULT_ROUTE: refund}),
            (refund, log_ticket),
        ],
    )
    return App(name="wendlow_support", root_agent=wf)


def one_case(tmp_path: Path) -> Path:
    eval_set = json.loads((EVALS / "support.evalset.json").read_text())
    eval_set["eval_cases"] = [
        c for c in eval_set["eval_cases"] if c["eval_id"] == "ananya_two_mugs"
    ]
    (tmp_path / "ananya.test.json").write_text(json.dumps(eval_set))
    config = json.loads((EVALS / "test_config.json").read_text())
    offline = ("tool_trajectory_avg_score", "refund_claims_are_backed")  # no judge model needed
    config["criteria"] = {k: v for k, v in config["criteria"].items() if k in offline}
    (tmp_path / "test_config.json").write_text(json.dumps(config))
    return tmp_path


@pytest.mark.asyncio
async def test_ananyas_case_passes(tmp_path):
    app = ananya_bot("Your refund would be $25.65. Shall I go ahead?")
    await AgentEvaluator.evaluate(app, str(one_case(tmp_path)), num_runs=1)


@pytest.mark.asyncio
async def test_a_refund_claimed_but_not_issued_fails(tmp_path):
    app = ananya_bot("All done: refund R-9999 is on its way.")  # no refund was issued
    with pytest.raises(AssertionError, match="refund_claims_are_backed"):
        await AgentEvaluator.evaluate(app, str(one_case(tmp_path)), num_runs=1)
