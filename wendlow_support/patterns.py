"""Chapter 5: two more shapes a workflow can take, shown on small examples.

Neither is part of the support bot; both are tested in tests/unit/test_routing.py.
"""

from google.adk import Context, Event, Workflow
from google.adk.workflow import JoinNode, node

from services import faq, orders


# [start:fan-out]
async def check_order(node_input: str) -> dict:
    found = orders.get_order("WH-10388")
    return {"order_status": found["status"] if found else "unknown"}


async def check_known_issues(node_input: str) -> dict:
    return {"known_issue": bool(faq.search("app will not pair kettle"))}


gather = JoinNode(name="gather")


def combine(node_input: dict) -> Event:
    merged = {k: v for part in node_input.values() for k, v in part.items()}
    return Event(output=merged)


parallel_checks = Workflow(
    name="parallel_checks",
    edges=[
        ("START", check_order, gather),
        ("START", check_known_issues, gather),
        (gather, combine),
    ],
)
# [end:fan-out]


# [start:dynamic]
@node
def try_step(node_input: int) -> int:
    """One troubleshooting step. In this example, it only counts."""
    return node_input + 1


@node(rerun_on_resume=True)
async def troubleshoot(ctx: Context, node_input) -> Event:
    """A loop in ordinary Python: at most five steps."""
    attempt = 0
    while attempt < 5:
        attempt = await ctx.run_node(try_step, node_input=attempt)
        if attempt >= 3:  # in this example, the third step works
            break
    return Event(output={"attempts": attempt})


dynamic_troubleshooter = Workflow(
    name="dynamic_troubleshooter",
    edges=[("START", troubleshoot)],  # one step
)
# [end:dynamic]
