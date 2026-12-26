"""Chapter 19: the lifecycle decides when an agent may go live, change or retire."""

from dataclasses import replace

import pytest

from wendlow_platform import REGISTRY, AgentRecord
from wendlow_platform.lifecycle import (
    ALLOWED,
    REQUIREMENTS,
    STAGES,
    Evidence,
    LifecycleError,
    move,
    publish_check,
    record_change,
)

NAMES = {
    "owner": "Aaradhya",
    "business": "Aaradhya",
    "security": "Harshit",
    "privacy": "Harshit",
}


def agent(risk="high", status="draft"):
    return AgentRecord(name=f"test_{risk}", owner="Someone", purpose="Test.", risk=risk,
                       data=(), status=status)  # fmt: skip


def ready(record, **gaps):
    """Evidence that just passes for a high-risk agent, apart from the gaps."""
    full = Evidence(
        agent=record.name,
        version=record.version,
        eval_cases=20,
        eval_pass_rate=0.95,
        sign_offs=NAMES,
        red_team_passed=True,
        runbook="https://wiki.wendlowhome.example/runbooks/support-bot",
    )
    return replace(full, **gaps)


def go_live(record):
    return move(move(record, "approved", ready(record)), "live")


def first_set(record):
    return Evidence(record.name, 1, 5, 1.0, {"owner": "Aaradhya"})


def test_khushis_first_set_is_not_enough_for_a_high_risk_agent():
    assert publish_check(agent("high"), first_set(agent("high"))) == [
        "evaluation set has 5 cases; needs 20",
        "sign-off missing: business",
        "sign-off missing: privacy",
        "sign-off missing: security",
        "red-team cases not passed",
        "no runbook",
    ]


def test_the_same_set_is_enough_for_a_low_risk_agent():
    assert publish_check(agent("low"), first_set(agent("low"))) == []


def test_the_requirements_are_the_ones_the_book_prints():
    low, medium, high = (REQUIREMENTS[risk] for risk in ("low", "medium", "high"))
    assert (low.min_cases, low.min_pass_rate, low.sign_offs) == (5, 0.80, {"owner"})
    assert (medium.min_cases, medium.min_pass_rate) == (10, 0.90)
    assert medium.sign_offs == {"owner", "security", "privacy"}
    assert (high.min_cases, high.min_pass_rate, high.sign_offs) == (20, 0.95, set(NAMES))
    assert [r.red_team for r in (low, medium, high)] == [False, False, True]
    assert [r.runbook for r in (low, medium, high)] == [False, True, True]
    assert len(STAGES) == 10


@pytest.mark.parametrize(
    "gap,message",
    [
        ({"agent": "another_agent"}, "evidence isn't for test_high v1"),
        ({"version": 2}, "evidence isn't for test_high v1"),
        ({"eval_cases": 19}, "evaluation set has 19 cases; needs 20"),
        ({"eval_pass_rate": 0.946}, "pass rate 94.6%; needs 95%"),
        ({"eval_pass_rate": float("nan")}, "pass rate nan%; needs 95%"),
        ({"eval_pass_rate": 96}, "pass rate 9600.0%; needs 95%"),
        ({"sign_offs": {**NAMES, "privacy": " "}}, "sign-off missing: privacy"),
        ({"red_team_passed": False}, "red-team cases not passed"),
        ({"red_team_passed": "no"}, "red-team cases not passed"),
        ({"runbook": " "}, "no runbook"),
    ],
)
def test_each_gap_alone_stops_a_high_risk_agent(gap, message):
    assert publish_check(agent(), ready(agent())) == []
    assert publish_check(agent(), ready(agent(), **gap)) == [message]


def test_an_agent_that_changes_something_is_not_low_risk():
    payer = replace(agent("low"), actions=("refunds",))
    assert publish_check(payer, ready(payer)) == ["rated low, but it can change refunds"]


def test_cannot_be_approved_without_passing_the_check():
    with pytest.raises(LifecycleError, match="not ready: .*evaluation set has 0 cases"):
        move(agent(), "approved")
    assert "test_high" not in REGISTRY


def test_happy_path_and_register_updated():
    live = go_live(agent())
    assert live.status == "live" and REGISTRY[live.name] == live


def test_only_the_arrows_in_the_figure_are_allowed():
    arrows = {
        "draft": {"approved", "retired"},
        "approved": {"live", "draft", "retired"},
        "live": {"paused", "draft", "retired"},
        "paused": {"live", "draft", "retired"},
        "retired": set(),
    }
    assert set(ALLOWED) == set(arrows)
    for old in arrows:
        for new in arrows:
            REGISTRY.pop("test_high", None)
            record = agent(status=old)
            if new in arrows[old]:
                assert move(record, new, ready(record)).status == new
            else:
                with pytest.raises(LifecycleError, match=f"from {old} to {new}"):
                    move(record, new, ready(record))


@pytest.mark.parametrize("kind", ["model", "tools", "faq", "Model", "a new product range"])
@pytest.mark.parametrize("status", ["draft", "approved", "live", "paused"])
def test_a_material_change_needs_a_new_check(kind, status):
    changed = record_change(agent(status=status), kind)
    assert (changed.status, changed.version) == ("draft", 2)
    assert REGISTRY[changed.name] == changed
    with pytest.raises(LifecycleError, match="evidence isn't for test_high v2"):
        move(changed, "approved", ready(agent()))  # last version's evidence
    assert move(changed, "approved", ready(changed)).status == "approved"


def test_a_typo_needs_no_new_check():
    live = go_live(agent())
    assert record_change(live, "typo") == live == REGISTRY[live.name]


def test_retired_is_final():
    retired = move(agent(status="paused"), "retired")
    for back in (lambda: move(retired, "live"), lambda: record_change(retired, "model")):
        with pytest.raises(LifecycleError, match="from retired"):
            back()


def test_an_old_copy_cannot_undo_a_later_decision():
    live = go_live(agent())
    retired = move(live, "retired")
    for late in (lambda: move(live, "paused"), lambda: record_change(live, "typo")):
        with pytest.raises(LifecycleError, match="the register has changed"):
            late()
    assert REGISTRY[live.name] == retired
