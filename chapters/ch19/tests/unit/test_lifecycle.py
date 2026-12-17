"""Chapter 19: the lifecycle decides when an agent may go live, change or retire."""

import pytest

from wendlow_platform import REGISTRY, AgentRecord
from wendlow_platform.lifecycle import (
    Evidence,
    LifecycleError,
    move,
    publish_check,
    record_change,
)


def agent(risk="high", status="draft"):
    return AgentRecord(name=f"test_{risk}", owner="Someone", purpose="Test.", risk=risk,
                       data=(), status=status)  # fmt: skip


READY = Evidence(
    eval_cases=24,
    eval_pass_rate=0.96,
    sign_offs={"owner", "security", "privacy", "business"},
    red_team_done=True,
    runbook="https://wiki.wendlowhome.example/runbooks/support-bot",
)


def test_khushis_first_set_is_not_enough_for_a_high_risk_agent():
    first = Evidence(eval_cases=5, eval_pass_rate=1.0, sign_offs={"owner"})
    missing = publish_check(agent("high"), first)
    assert "evaluation set has 5 cases; needs 20" in missing
    assert "sign-off missing: security" in missing and "no runbook" in missing


def test_the_same_set_is_enough_for_a_low_risk_agent():
    first = Evidence(eval_cases=5, eval_pass_rate=1.0, sign_offs={"owner"})
    assert publish_check(agent("low"), first) == []


def test_cannot_be_approved_without_passing_the_check():
    with pytest.raises(LifecycleError, match="not ready"):
        move(agent(), "approved", Evidence())


def test_happy_path_and_register_updated():
    live = move(move(agent(), "approved", READY), "live")
    assert live.status == "live" and REGISTRY[live.name].status == "live"


def test_a_model_change_sends_a_live_agent_back_to_draft():
    live = move(move(agent(), "approved", READY), "live")
    assert record_change(live, "model").status == "draft"
    assert record_change(live, "typo in a FAQ answer").status == "live"


def test_retired_is_final():
    retired = move(agent(status="paused"), "retired")
    with pytest.raises(LifecycleError):
        move(retired, "live")
