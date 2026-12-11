"""Chapter 18: every App is built by the platform, inherits its guardrails and is registered."""

import pytest
from google.adk import Agent

from tests.fakes import ScriptedLlm
from tests.helpers import run_app
from wendlow_platform import REGISTRY, AgentRecord, PlatformError, build_app
from wendlow_platform.guardrails import WendlowPolicyPlugin
from wendlow_stock.agent import app as stock_app
from wendlow_stock.agent import root_agent as stock_agent
from wendlow_support.agent import app as support_app


def record(name="sales_helper", owner="Sales operations lead"):
    return AgentRecord(name=name, owner=owner, purpose="Test.", risk="low", data=())


def test_both_teams_apps_inherit_the_policy_first():
    for app in (support_app, stock_app):
        assert isinstance(app.plugins[0], WendlowPolicyPlugin)


def test_both_apps_are_registered_with_owners():
    assert REGISTRY["wendlow_support"].risk == "high"
    assert REGISTRY["wendlow_stock"].owner


def test_unapproved_model_is_refused():
    rogue = Agent(name="rogue", model="gemini-flash-latest", instruction="Hi")
    with pytest.raises(PlatformError, match="unapproved model"):
        build_app(record(), rogue, allowed_tools={})


def test_agent_without_an_owner_is_refused():
    agent = Agent(name="helper", model="gemini-3.5-flash", instruction="Hi")
    with pytest.raises(PlatformError, match="owner"):
        build_app(record(owner=""), agent, allowed_tools={})


@pytest.mark.asyncio
async def test_new_team_cannot_call_tools_it_did_not_list():
    def delete_customer(customer: str) -> dict:
        """Delete a customer record."""
        return {"status": "deleted"}

    model = ScriptedLlm(replies=[("delete_customer", {"customer": "olivia"}), "Done."])
    agent = Agent(name="helper", model="gemini-3.5-flash", tools=[delete_customer])
    app = build_app(record(), agent, allowed_tools={"helper": set()})  # nothing allowed
    app.root_agent.model = model  # scripted for the test, after the platform's checks
    from google.genai import types

    events, _ = await run_app(app, [types.Part(text="delete olivia")])
    result = [fr.response for e in events for fr in e.get_function_responses()][0]
    assert result["status"] == "error"


@pytest.mark.asyncio
async def test_stock_agent_answers_through_its_tool():
    from google.genai import types

    stock = stock_agent.model_copy(
        update={"model": ScriptedLlm(replies=[("check_stock", {"sku": "PEBBLE-MUG"}), "380."])}
    )
    app = build_app(
        record("stock_test"), stock_agent, allowed_tools={"stock_agent": {"check_stock"}}
    )
    app.root_agent = stock
    events, _ = await run_app(app, [types.Part(text="How many Pebble mugs?")])
    result = [fr.response for e in events for fr in e.get_function_responses()][0]
    assert result == {"status": "found", "sku": "PEBBLE-MUG", "in_stock": 380}


def test_stock_agent_is_offered_over_a2a():
    pytest.importorskip("a2a")
    from starlette.testclient import TestClient

    from wendlow_stock.a2a_server import a2a_app

    with TestClient(a2a_app) as client:
        card = client.get("/.well-known/agent-card.json").json()
    assert card["name"] == "stock_agent"
    assert "check_stock" in [skill["name"] for skill in card["skills"]]
