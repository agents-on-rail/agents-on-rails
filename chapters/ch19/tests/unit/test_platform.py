"""Chapter 18: every App is built by the platform, inherits its guardrails and is registered."""

from dataclasses import replace

import pytest
from google.adk import Agent, Workflow
from google.adk.apps.app import EventsCompactionConfig
from google.adk.apps.llm_event_summarizer import LlmEventSummarizer
from google.adk.models import FallbackModel, Gemini
from google.adk.tools.agent_tool import AgentTool
from google.genai import types

from tests.fakes import ScriptedLlm
from tests.helpers import run_app, texts
from wendlow_platform import REGISTRY, AgentRecord, PlatformError, build_app
from wendlow_platform.guardrails import WendlowPolicyPlugin
from wendlow_stock.agent import app as stock_app
from wendlow_stock.agent import check_stock
from wendlow_support.agent import app as support_app

TWO = ["gemini-3.8-flash", "gemini-flash-latest"]  # the second one isn't approved


def record(name="sales_helper", owner="Sales operations lead", risk="low"):
    return AgentRecord(name=name, owner=owner, purpose="Test.", risk=risk, data=())


def helper(name="helper", **settings):
    return Agent(name=name, **{"model": "gemini-3.8-flash", "instruction": "Hi", **settings})


def rogue(**settings):
    return helper("rogue", model="gemini-flash-latest", **settings)


def flow(agent):
    return Workflow(name="flow", edges=[("START", agent)])


def step(node_input):
    return "a"


def results(events):
    return [fr.response for e in events for fr in e.get_function_responses()]


def test_both_teams_apps_inherit_the_policy_first():
    for app in (support_app, stock_app):
        assert isinstance(app.plugins[0], WendlowPolicyPlugin)


def test_each_team_gets_its_own_settings():
    bot, other = support_app.plugins[0], build_app(record(), helper(), {}).plugins[0]
    assert (
        bot.internal_agents == {"calculator", "classifier"} and "refund_agent" in bot.allowed_tools
    )
    assert other.internal_agents == frozenset() and other.allowed_tools == {}


def test_both_apps_are_registered_with_owners():
    bot = REGISTRY["wendlow_support"]
    assert (bot.risk, bot.status, bot.actions) == ("high", "live", ("refunds", "tickets"))
    assert REGISTRY["wendlow_stock"].owner and REGISTRY["wendlow_stock"].status == "draft"
    with pytest.raises(AttributeError):  # a record is replaced, never edited
        bot.risk = "low"


@pytest.mark.parametrize(
    "root",
    [
        rogue,
        lambda: helper(sub_agents=[rogue()]),
        lambda: helper(tools=[AgentTool(agent=rogue())]),
        lambda: helper(model=FallbackModel(models=["gemini-3.8-flash", "gemini-flash-latest"])),
        lambda: Workflow(name="w", edges=[("START", step, {"a": rogue()})]),
        lambda: Workflow(name="w", edges=[("START", (helper(), rogue()))]),  # side by side
        lambda: Workflow(name="w", edges=[("START", step, {"a": (helper(), rogue())})]),
        lambda: Workflow(name="w", edges=[("START", flow(rogue()))]),  # a workflow in a workflow
        lambda: flow(rogue(parallel_worker=True)),
        lambda: flow(AgentTool(agent=rogue())),  # an agent as a tool, as a step
        lambda: helper(tools=[flow(rogue())]),  # a workflow as a tool
        lambda: helper(model=FallbackModel(models=[FallbackModel(models=TWO)])),
    ],
)
def test_unapproved_model_is_refused_wherever_it_is(root):
    with pytest.raises(PlatformError, match="uses unapproved model gemini-flash-latest"):
        build_app(record("refused"), root(), allowed_tools={})
    assert "refused" not in REGISTRY


def test_the_model_that_writes_summaries_is_checked_too():
    writer = LlmEventSummarizer(llm=Gemini(model="gemini-flash-latest"))
    summaries = EventsCompactionConfig(compaction_interval=5, overlap_size=1, summarizer=writer)
    with pytest.raises(PlatformError, match="the summarizer uses unapproved"):
        build_app(record("refused"), helper(), {}, events_compaction_config=summaries)


def test_agents_that_use_each_other_are_checked_once():
    first, second = helper("first"), helper("second")
    first.tools, second.tools = [AgentTool(agent=second)], [AgentTool(agent=first)]
    assert build_app(record("circle"), first, allowed_tools={}).name == "circle"


@pytest.mark.parametrize(
    "bad,allowed,why",
    [
        (record("refused", owner=" "), {}, "needs an owner"),
        (record("refused", risk="banana"), {}, "risk must be"),
        (record("wendlow_support"), {}, "another agent is registered"),
        (record("refused"), None, "list the tools"),
        (record("refused"), {"helper": "undelete_customers"}, "as a set"),
        (record("refused"), {"helper": {"delete_customer": False}}, "as a set"),
    ],
)
def test_a_record_or_allow_list_that_breaks_a_rule_is_refused(bad, allowed, why):
    with pytest.raises(PlatformError, match=why):
        build_app(bad, helper(), allowed_tools=allowed)
    assert "refused" not in REGISTRY and REGISTRY["wendlow_support"].risk == "high"


def test_an_app_that_adk_refuses_is_not_registered():
    with pytest.raises(ValueError):
        build_app(record("bad name!"), helper(), allowed_tools={})
    assert "bad name!" not in REGISTRY


@pytest.mark.parametrize("setting", [{"include_plugins": False}, {"skip_summarization": True}])
@pytest.mark.parametrize("boss", [lambda tool: helper("boss", tools=[tool]), flow])
def test_a_helper_cannot_be_taken_out_of_the_policy(boss, setting):
    [name] = setting
    with pytest.raises(PlatformError, match=f"helper: {name}="):
        root = boss(AgentTool(agent=helper(), **setting))
        build_app(record("refused"), root, allowed_tools={"boss": {"helper"}})


@pytest.mark.asyncio
async def test_new_team_cannot_call_tools_it_did_not_list():
    def delete_customer(customer: str) -> dict:
        """Delete a customer record."""
        return {"status": "deleted"}

    model = ScriptedLlm(replies=[("delete_customer", {"customer": "olivia"}), "Done."])
    agent = helper(tools=[delete_customer])
    app = build_app(record(), agent, allowed_tools={"helper": set()})  # nothing allowed
    app.root_agent.model = model  # scripted for the test, after the platform's checks
    events, _ = await run_app(app, [types.Part(text="delete olivia")])
    assert results(events)[0]["status"] == "error"


@pytest.mark.asyncio
async def test_the_support_bots_exceptions_are_not_inherited():
    """Another team's "calculator" is checked, and hears nothing about refunds."""

    def pay_supplier() -> dict:
        """Pay a supplier's invoice."""
        return {"status": "blocked", "message": "The account is on hold."}

    agent = helper("calculator", tools=[pay_supplier])
    app = build_app(record("finance"), agent, allowed_tools={"calculator": {"pay_supplier"}})
    app.root_agent.model = ScriptedLlm(replies=[("pay_supplier", {}), "Take 20% off!"])
    events, _ = await run_app(app, [types.Part(text="pay them")])
    assert texts(events) == ["I'm sorry, I can't help with that here."]


@pytest.mark.asyncio
async def test_stock_agent_answers_through_its_tool(monkeypatch):
    assert stock_app.plugins[0].allowed_tools == {"stock_agent": {"check_stock"}}
    model = ScriptedLlm(replies=[("check_stock", {"item": "PEBBLE-MUG"}), "380."])
    monkeypatch.setattr(stock_app.root_agent, "model", model)
    events, _ = await run_app(stock_app, [types.Part(text="How many Pebble mugs?")])
    assert results(events)[0]["in_stock"] == 380


@pytest.mark.parametrize(
    "asked,status,codes",
    [
        ("calder-sofa-3", "found", None),
        ("Calder three-seat sofa", "found", None),
        ("Calder sofa", "not_found", ["CALDER-SOFA-3"]),
        ("mugs", "not_found", ["PEBBLE-MUG"]),
        ("garden chair", "not_found", []),
        (10399, "not_found", []),  # a type hint is a request, not a check
    ],
)
def test_stock_is_found_by_code_or_name(asked, status, codes):
    answer = check_stock(asked)
    assert answer["status"] == status
    assert codes is None or list(answer["similar"]) == codes


def test_an_app_can_be_built_again_after_its_status_moved():
    first = record("again")
    build_app(first, helper(), allowed_tools={})
    REGISTRY["again"] = replace(first, status="live", version=2)
    build_app(first, helper(), allowed_tools={})
    assert (REGISTRY["again"].status, REGISTRY["again"].version) == ("live", 2)
    with pytest.raises(PlatformError, match="another agent is registered"):
        build_app(replace(first, risk="high"), helper(), allowed_tools={})
    REGISTRY["again"] = replace(first, status="retired")
    with pytest.raises(PlatformError, match="again is retired"):
        build_app(first, helper(), allowed_tools={})


def test_a_status_the_lifecycle_does_not_know_is_refused():
    with pytest.raises(PlatformError, match="status must be one of draft, approved"):
        build_app(replace(record("refused"), status="Lvie"), helper(), allowed_tools={})
    assert "refused" not in REGISTRY
