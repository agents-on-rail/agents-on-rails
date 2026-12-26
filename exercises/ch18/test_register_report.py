"""Chapter 18 exercise: a report of the agent register, for the leadership team."""

from wendlow_platform import REGISTRY
from wendlow_sales.agent import app as _sales  # noqa: F401  (importing an App registers it)
from wendlow_stock.agent import app as _stock  # noqa: F401
from wendlow_support.agent import app as _support  # noqa: F401


def register_report() -> list[str]:
    """One line per agent, riskiest first: name, owner, risk, status and what it can change."""
    order = {"high": 0, "medium": 1, "low": 2}
    lines = []
    for r in sorted(REGISTRY.values(), key=lambda r: (order.get(r.risk, 3), r.name)):
        actions = ", ".join(r.actions) or "nothing"
        lines.append(f"{r.name} | {r.owner} | {r.risk} | {r.status} | changes: {actions}")
    return lines


def test_report_puts_the_riskiest_agent_first():
    report = register_report()
    print(*report, sep="\n")  # shown when pytest runs with -s
    assert report[0].startswith("wendlow_support | Head of Customer Experience | high")
    assert any(line.startswith("wendlow_stock") and "changes: nothing" in line for line in report)
