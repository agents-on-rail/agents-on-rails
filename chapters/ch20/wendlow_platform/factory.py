"""Every App on the platform is built here, so every team gets the guardrails (Chapter 18)."""

from __future__ import annotations

from dataclasses import replace

from google.adk.apps import App
from google.adk.models import FallbackModel

from .guardrails import WendlowPolicyPlugin
from .registry import REGISTRY, RISKS, STATUSES, AgentRecord

# [start:approved-models]
# Owned by the platform team. A model that isn't here can't go into an App.
APPROVED_MODELS = {"gemini-3.8-flash", "gemini-3.5-flash-lite"}
# [end:approved-models]

NEUTRAL_REPLY = "I'm sorry, I can't help with that here."


class PlatformError(ValueError):
    """An App that breaks a platform rule; it is refused before it can run."""


def find_agents(root) -> list:
    """Every agent the App can reach: workflow steps, sub-agents, and agents used as tools.

    It can't see an agent that a function starts with ctx.run_node(), or a model that a
    callback changes during a run. Those need a review.
    """
    found, seen, todo = [], set(), [root]
    while todo:
        node = todo.pop()
        if node is None or id(node) in seen:  # two agents may use each other
            continue
        seen.add(id(node))
        if hasattr(node, "model"):
            found.append(node)
        graph = getattr(node, "graph", None)  # a workflow's steps, however they're written
        todo += graph.nodes if graph else []
        todo.append(getattr(node, "_node", None))  # the agent inside a parallel worker
        todo += getattr(node, "sub_agents", None) or []
        for tool in getattr(node, "tools", None) or []:
            if not getattr(tool, "include_plugins", True):
                raise PlatformError(f"{tool.name}: include_plugins=False switches the policy off")
            todo.append(getattr(tool, "agent", None))
    return found


def model_names(model) -> list[str]:
    """The names behind an agent's model: one, or all those of a FallbackModel."""
    models = model.models if isinstance(model, FallbackModel) else [model]
    return [m if isinstance(m, str) else m.model for m in models]


def check_record(record: AgentRecord) -> None:
    """An owner, a risk rating the lifecycle knows, and a name nobody else uses."""
    if not (record.owner or "").strip():
        raise PlatformError(f"{record.name}: every agent needs an owner")
    if record.risk not in RISKS:
        raise PlatformError(f"{record.name}: risk must be one of {', '.join(RISKS)}")
    if record.status not in STATUSES:
        raise PlatformError(f"{record.name}: status must be one of {', '.join(STATUSES)}")
    known = REGISTRY.get(record.name, record)
    if known.status == "retired":
        raise PlatformError(f"{record.name} is retired: a returning agent needs a new name")
    # Its status and version may have moved on since the App was first built (Chapter 19).
    if replace(known, status=record.status, version=record.version) != record:
        raise PlatformError(f"{record.name}: another agent is registered under this name")


def check_allow_list(record: AgentRecord, allowed_tools: dict[str, set[str]]) -> None:
    """A list for this App, even an empty one: never another team's by default."""
    if allowed_tools is None:
        raise PlatformError(f"{record.name}: list the tools each agent may use, even if none")
    if any(isinstance(tools, str) for tools in allowed_tools.values()):
        raise PlatformError(f'{record.name}: write {{"a_tool"}}, a set, not "a_tool"')


def check_models(record: AgentRecord, root_agent, app_settings: dict) -> None:
    """Every model, including the one that writes the summaries, is approved."""
    used = [(agent.name, agent.model) for agent in find_agents(root_agent)]
    compaction = app_settings.get("events_compaction_config")
    writer = getattr(getattr(compaction, "summarizer", None), "_llm", None)
    used += [("the summarizer", writer)] if writer else []
    for who, model in used:
        for name in model_names(model):
            if not name:
                raise PlatformError(f"{record.name}: {who} has no model of its own: name one")
            if name not in APPROVED_MODELS:
                raise PlatformError(f"{record.name}: {who} uses unapproved model {name}")


# [start:build-app]
def build_app(
    record: AgentRecord,
    root_agent,
    allowed_tools: dict[str, set[str]],
    plugins: list | None = None,
    internal_agents: frozenset[str] = frozenset(),
    safe_reply: str = NEUTRAL_REPLY,
    **app_settings,
) -> App:
    """The platform's way to make an App: checks, then inherited guardrails."""
    check_record(record)
    check_allow_list(record, allowed_tools)
    check_models(record, root_agent, app_settings)
    policy = WendlowPolicyPlugin(allowed_tools, internal_agents, safe_reply)
    app = App(
        name=record.name,
        root_agent=root_agent,
        plugins=[policy, *(plugins or [])],  # the policy always comes first
        **app_settings,
    )
    REGISTRY.setdefault(record.name, record)  # only an App that passed is registered
    return app


# [end:build-app]
