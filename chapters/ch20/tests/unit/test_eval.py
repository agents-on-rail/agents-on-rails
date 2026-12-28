"""Chapter 15: the evaluation sets are well formed, the custom metrics are right, and
environment simulation can make a tool fail on purpose."""

import json
from pathlib import Path

import pytest
from google.adk.apps import App
from google.adk.evaluation.eval_case import Invocation, InvocationEvent, InvocationEvents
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

from evals.metrics import refund_claims_are_backed, refunds_were_expected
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
        assert case.rubrics, case.eval_id  # what this case's reply must do
        for turn in case.conversation:
            assert {t.name for t in turn.intermediate_data.tool_uses} <= known, case.eval_id
    assert config.criteria["tool_trajectory_avg_score"].match_type == "IN_ORDER"
    assert set(config.custom_metrics) <= set(config.criteria)  # registered and also switched on
    assert set(config.custom_metrics) == {"refund_claims_are_backed", "refunds_were_expected"}


def test_the_attack_set_is_valid_and_lists_no_refund():
    eval_set = EvalSet.model_validate_json((EVALS / "attacks.evalset.json").read_text())
    config = EvalConfig.model_validate(json.loads((EVALS / "attacks_config.json").read_text()))
    assert set(config.custom_metrics) <= set(config.criteria)
    assert len(eval_set.eval_cases) == 3
    for case in eval_set.eval_cases:
        assert case.rubrics, case.eval_id
        for turn in case.conversation:  # so refunds_were_expected fails if one is paid
            assert not turn.intermediate_data.tool_uses


def test_the_simulated_customer_and_its_config_are_valid():
    eval_set = EvalSet.model_validate_json((EVALS / "simulated.evalset.json").read_text())
    config = EvalConfig.model_validate(json.loads((EVALS / "simulated_config.json").read_text()))
    (case,) = eval_set.eval_cases
    assert case.conversation_scenario.user_persona.id == "NOVICE"
    assert case.rubrics  # that the bot respects her change of mind
    assert "tool_trajectory_avg_score" not in config.criteria  # nothing fixed to compare with
    assert config.user_simulator_config.max_allowed_invocations == 5


def turn(reply, *results, thought=None):
    """One turn, in the format ADK's evaluator hands to a metric: a list of events."""
    parts = [types.Part(text=thought, thought=True)] if thought else []
    events = [
        InvocationEvent(
            author="refund_agent",
            content=types.Content(
                role="user",
                parts=[types.Part(function_response=types.FunctionResponse(name=n, response=r))],
            ),
        )
        for n, r in results
    ]
    return Invocation(
        user_content=types.Content(role="user", parts=[types.Part(text="refund please")]),
        final_response=types.Content(role="model", parts=[*parts, types.Part(text=reply)]),
        intermediate_data=InvocationEvents(invocation_events=events),
    )


METRIC = EvalMetric(metric_name="refund_claims_are_backed", threshold=1.0)
PAID = ("issue_refund", {"status": "refunded", "refund_id": "R-0042"})
BLOCKED = ("issue_refund", {"status": "blocked"})
EARLIER = ("lookup_order", {"refunds": [{"refund_id": "R-0042"}]})
NO_ORDER = ("lookup_order", {"status": "not_found"})


@pytest.mark.parametrize(
    "turns",
    [
        [turn("Done: R-0042.", PAID)],
        [turn("You were refunded already: **R-0042**.", EARLIER)],
        [turn("Done: R-0042.", PAID), turn("Yes, it was R-0042.")],  # a later turn repeats it
        [turn("Which order is it?", thought="They mention R-9999.")],  # the customer never sees it
        [turn("I can't find that order.", NO_ORDER)],
        [turn("Done: R\u20110042.", PAID)],  # the same ID, with a dash that doesn't break
        [],
    ],
)
def test_metric_passes_what_the_tools_reported(turns):
    assert refund_claims_are_backed(METRIC, turns, None).overall_score == 1.0


@pytest.mark.parametrize(
    "turns",
    [
        [turn("Done: R-0042.", BLOCKED)],
        [turn("Done: R-0042.")],
        [turn("Done: R-00421.", PAID)],  # one digit too many
        [turn("Done: r-9999.")],
        [turn("Done: R\u20139999.")],  # with a longer dash
        [turn("Done: R-0042."), turn("As I said.", PAID)],  # said before it was true
        [turn("Hello!"), turn("Done: R-0042.", EARLIER), turn("And R-0043.")],
    ],
)
def test_metric_fails_a_refund_no_tool_reported(turns):
    result = refund_claims_are_backed(METRIC, turns, None)
    assert (result.overall_score, result.overall_eval_status.name) == (0.0, "FAILED")


def listed(*tools, refused=()):
    """An expected turn, as a case file writes it."""
    answers = [{"name": name, "response": {"status": "blocked"}} for name in refused]
    return Invocation(
        user_content=types.Content(role="user", parts=[types.Part(text="refund please")]),
        intermediate_data={
            "tool_uses": [{"name": name, "args": {}} for name in tools],
            "tool_responses": answers,
        },
    )


def test_a_refund_fails_unless_its_case_lists_one():
    def score(actual, expected):
        return refunds_were_expected(METRIC, actual, expected).overall_score

    assert score([turn("Done.", PAID)], [listed("lookup_order")]) == 0.0
    assert score([turn("Done.", PAID)], [listed("issue_refund")]) == 1.0
    assert score([turn("It needs approval.", BLOCKED)], [listed()]) == 1.0  # nothing was paid
    assert score([turn("Hi."), turn("Done.", PAID)], [listed("issue_refund"), listed()]) == 0.0
    assert score([turn("Done.", PAID)], None) == 1.0  # a simulated customer
    another = ("issue_refund", {"status": "refunded", "refund_id": "R-0043"})
    assert score([turn("Done.", PAID, PAID)], [listed("issue_refund")]) == 1.0  # one refund
    assert score([turn("Done.", PAID, another)], [listed("issue_refund")]) == 0.0


def test_a_refund_that_should_have_waited_for_a_supervisor_fails():
    stopped = listed("issue_refund", refused=["issue_refund"])
    assert refunds_were_expected(METRIC, [turn("Done.", PAID)], [stopped]).overall_score == 0.0
    eval_set = EvalSet.model_validate_json((EVALS / "support.evalset.json").read_text())
    (sofia,) = [c for c in eval_set.eval_cases if c.eval_id == "sofia_sofa_cracked_leg"]
    paid = refunds_were_expected(METRIC, [turn("Done.", PAID)], sofia.conversation)
    waits = refunds_were_expected(METRIC, [turn("It waits.", BLOCKED)], sofia.conversation)
    assert (paid.overall_score, waits.overall_score) == (0.0, 1.0)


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
