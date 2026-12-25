"""Chapter 5: each kind of message reaches one specialist, and every branch is logged."""

import pytest
from google.adk import Workflow
from google.adk.workflow import DEFAULT_ROUTE

from services import tickets
from tests.fakes import ScriptedLlm
from tests.helpers import run_once, texts
from wendlow_support import agents
from wendlow_support.nodes import identify_customer, log_ticket, route_request
from wendlow_support.patterns import dynamic_troubleshooter, parallel_checks


def scripted(agent, *replies):
    return agent.model_copy(update={"model": ScriptedLlm(replies=list(replies))})


def bot(category: str):
    classifier = scripted(agents.classifier, f'{{"category": "{category}"}}')
    refund = scripted(agents.refund_agent, "refund reply")
    tech = scripted(agents.technical_agent, "technical reply")
    general = scripted(agents.general_agent, "general reply")
    return Workflow(
        name="wendlow_support",
        edges=[
            (
                "START",
                identify_customer,
                classifier,
                route_request,
                {"refund": refund, "technical": tech, DEFAULT_ROUTE: general},
            ),
            (refund, log_ticket),
            (tech, log_ticket),
            (general, log_ticket),
        ],
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "category,agent",
    [("refund", "refund_agent"), ("technical", "technical_agent"), ("general", "general_agent")],
)
async def test_each_category_reaches_one_agent(category, agent):
    before = len(tickets.TICKETS)
    events, _ = await run_once(bot(category), "My order WH-10417")
    replies = [
        t for a in ("refund_agent", "technical_agent", "general_agent") for t in texts(events, a)
    ]
    assert replies == [f"{agent.split('_')[0]} reply"]
    assert len(tickets.TICKETS) == before + 1


def test_unexpected_category_goes_to_general():
    assert route_request({"category": "lottery"}, "hi").actions.route == "general"
    assert route_request("not a dict", "hi").actions.route == "general"


@pytest.mark.asyncio
async def test_parallel_checks_join_both_results():
    events, _ = await run_once(parallel_checks, "app crashes")
    outputs = [e.output for e in events if e.output and isinstance(e.output, dict)]
    assert {"order_status": "delivered", "known_issue": True} in outputs


@pytest.mark.asyncio
async def test_dynamic_loop_stops_when_a_step_works():
    events, _ = await run_once(dynamic_troubleshooter, "go")
    assert {"attempts": 3} in [e.output for e in events]


@pytest.mark.asyncio
async def test_an_unexpected_category_still_gets_a_reply_and_a_ticket():
    before = len(tickets.TICKETS)
    events, _ = await run_once(bot("lottery"), "My order WH-10417")
    assert texts(events, "general_agent") == ["general reply"]
    assert len(tickets.TICKETS) == before + 1
