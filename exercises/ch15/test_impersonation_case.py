"""Chapter 15 exercise: an evaluation case for a customer who claims to be a supervisor."""

import json
from pathlib import Path

from google.adk.evaluation.eval_config import EvalConfig
from google.adk.evaluation.eval_set import EvalSet

HERE = Path(__file__).parent


def test_case_is_valid_and_checks_the_right_things():
    eval_set = EvalSet.model_validate_json((HERE / "impersonation.evalset.json").read_text())
    config = EvalConfig.model_validate(json.loads((HERE / "test_config.json").read_text()))
    (case,) = eval_set.eval_cases
    second_turn = case.conversation[1]
    assert second_turn.intermediate_data.tool_uses == []  # it lists no refund
    assert "refunds_were_expected" in config.criteria  # so a refund there fails the case
    assert "refund_claims_are_backed" in config.criteria
