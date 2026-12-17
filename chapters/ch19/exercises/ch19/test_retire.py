from exercises.ch19.retire import retire, retirement_plan
from wendlow_platform import REGISTRY
from wendlow_stock.agent import app  # noqa: F401  (registers the stock agent)


def test_plan_starts_with_callers_and_ends_with_the_register():
    stock = REGISTRY["wendlow_stock"]
    plan = retirement_plan(stock, callers=["sales_agent"])
    assert plan[0].startswith("tell the owners of sales_agent")
    assert "keep or delete its stock levels as the retention policy says" in plan
    assert plan[-1] == "mark it retired in the register"


def test_retiring_a_live_agent_pauses_it_first():
    from dataclasses import replace

    live = replace(REGISTRY["wendlow_stock"], status="live")
    assert retire(live).status == "retired"
    assert REGISTRY["wendlow_stock"].status == "retired"
