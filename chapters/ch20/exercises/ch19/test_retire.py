from dataclasses import replace

from exercises.ch19.retire import retire, retirement_plan
from wendlow_platform import REGISTRY
from wendlow_platform.lifecycle import move
from wendlow_stock.agent import app  # noqa: F401  (registers the stock agent)


def test_plan_starts_with_callers_and_ends_with_the_register():
    stock = REGISTRY["wendlow_stock"]
    plan = retirement_plan(stock, callers=["sales_agent"])
    assert plan[0].startswith("tell the owners of sales_agent")
    paused = plan.index("pause it with the emergency stop")
    assert plan.index("settle everything that still waits for a person, such as refunds") < paused
    assert "check that it can no longer read stock levels; don't delete them" in plan
    assert "keep or delete its sessions as the retention policy says" in plan
    assert not any("delete its stock levels" in step for step in plan)  # the warehouse's data
    assert plan[-1] == "mark it retired in the register"


def test_retiring_a_live_agent_pauses_it_first(monkeypatch):
    moves = []

    def noted(record, status):
        moves.append(status)
        return move(record, status)

    monkeypatch.setattr("exercises.ch19.retire.move", noted)
    live = replace(REGISTRY["wendlow_stock"], status="live")
    REGISTRY["wendlow_stock"] = live
    assert retire(live).status == "retired"
    assert moves == ["paused", "retired"]
    assert REGISTRY["wendlow_stock"].status == "retired"
