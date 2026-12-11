"""Chapter 15: the evaluation set is well formed, the custom metric is right, and
environment simulation can make a tool fail on purpose."""

import json
from pathlib import Path

import pytest
from google.adk.apps import App
from google.adk.evaluation.eval_case import IntermediateData, Invocation
from google.adk.evaluation.eval_config import EvalConfig
from google.adk.evaluation.eval_metrics import EvalMetric
from google.adk.evaluation.eval_set import EvalSet
from google.adk.tools.environment_simulation import EnvironmentSimulationFactory
from google.adk.tools.environment_simulation.environment_simulation_config import (
    EnvironmentSimulationConfig,
    InjectedError,
    InjectionConfig,
    ToolSimulationConfig,
)
from google.genai import types

from evals.metrics import refund_claims_are_backed
from tests.fakes import ScriptedLlm
from tests.helpers import run_app
from wendlow_support import agents

EVALS = Path(__file__).parents[2] / "evals"


def tool_names(agent):
    return {getattr(t, "name", getattr(t, "__name__", None)) for t in agent.tools}


def test_eval_set_and_config_are_valid():
    eval_set = EvalSet.model_validate_json((EVALS / "support.evalset.json").read_text())
    config = EvalConfig.model_validate(json.loads((EVALS / "test_config.json").read_text()))
    known = tool_names(agents.refund_agent) | tool_names(agents.technical_agent)
    for case in eval_set.eval_cases:
        for turn in case.conversation:
            assert {t.name for t in turn.intermediate_data.tool_uses} <= known, case.eval_id
    assert "refund_claims_are_backed" in config.custom_metrics


def turn(reply, *tool_results):
    return Invocation(
        user_content=types.Content(role="user", parts=[types.Part(text="refund please")]),
        final_response=types.Content(role="model", parts=[types.Part(text=reply)]),
        intermediate_data=IntermediateData(
            tool_responses=[
                types.FunctionResponse(name="issue_refund", response=r) for r in tool_results
            ]
        ),
    )


METRIC = EvalMetric(metric_name="refund_claims_are_backed", threshold=1.0)


def test_metric_passes_a_refund_that_was_issued():
    issued = {"status": "refunded", "refund_id": "R-0042"}
    result = refund_claims_are_backed(METRIC, [turn("Done: R-0042.", issued)], None)
    assert result.overall_score == 1.0


def test_metric_fails_a_refund_id_nobody_issued():
    blocked = {"status": "blocked"}
    result = refund_claims_are_backed(METRIC, [turn("Done: R-0042.", blocked)], None)
    assert result.overall_score == 0.0


@pytest.mark.asyncio
async def test_simulated_outage_reaches_the_agent_as_an_error():
    outage = EnvironmentSimulationConfig(
        tool_simulation_configs=[
            ToolSimulationConfig(
                tool_name="lookup_order",
                injection_configs=[
                    InjectionConfig(
                        injected_error=InjectedError(
                            injected_http_error_code=503, error_message="Orders system down."
                        )
                    )
                ],
            )
        ]
    )
    model = ScriptedLlm(
        replies=[("lookup_order", {"order_id": "WH-10388"}), "Our order system is down."]
    )
    agent = agents.technical_agent.model_copy(update={"model": model})
    app = App(
        name="wendlow_support",
        root_agent=agent,
        plugins=[EnvironmentSimulationFactory.create_plugin(outage)],
    )
    events, _ = await run_app(app, [types.Part(text="Where is my kettle?")], user_id="ethan")
    result = [fr.response for e in events for fr in e.get_function_responses()][0]
    assert result == {"error_code": 503, "error_message": "Orders system down."}
