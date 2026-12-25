"""Chapter 5: each kind of message reaches one specialist, and every branch is logged."""

from typing import get_args

import pytest
from google.adk import Workflow
from google.adk.artifacts import InMemoryArtifactService

from services import tickets
from tests.fakes import ScriptedLlm
from tests.helpers import run_chat, run_once, texts
from wendlow_support import agents
from wendlow_support.agent import root_agent
from wendlow_support.nodes import ROUTES, route_request
from wendlow_support.patterns import dynamic_troubleshooter, parallel_checks


def bot(*categories: str, **replies: list[str]) -> Workflow:
    """The bot's own workflow, with every model replaced by a script."""
    scripts = {
        "classifier": [f'{{"category": "{c}"}}' if c else "" for c in categories],
        "refund_agent": ["refund reply"],
        "technical_agent": ["technical reply"],
        "general_agent": ["general reply"],
        **replies,
    }
    workflow = root_agent.model_copy(deep=True)
    for node in workflow.graph.nodes:
        if node.name in scripts:
            node.model = ScriptedLlm(replies=scripts[node.name])
    return workflow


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
    assert route_request({"category": "lottery"}).actions.route == "general"
    assert route_request(None).actions.route == "general"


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


@pytest.mark.asyncio
async def test_an_empty_classifier_reply_still_gets_a_reply_and_a_ticket():
    before = len(tickets.TICKETS)
    events, _ = await run_once(bot(""), "My order WH-10417")
    assert texts(events, "general_agent") == ["general reply"]
    assert len(tickets.TICKETS) == before + 1


@pytest.mark.asyncio
async def test_a_follow_up_carries_the_last_reply():
    workflow = bot("technical", "general", technical_agent=["Restart the app. Did it work?"])
    await run_chat(
        workflow, "The app crashes", "No, it didn't", artifact_service=InMemoryArtifactService()
    )
    models = {n.name: n.model for n in workflow.graph.nodes if hasattr(n, "model")}
    for request in (models["classifier"].requests[1], models["general_agent"].requests[0]):
        assert "Our last reply: Restart the app." in request.config.system_instruction


def test_every_category_has_a_route():
    assert ROUTES == set(get_args(agents.Category))
