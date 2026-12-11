"""Every App on the platform is built here, so no team can forget a guardrail (Chapter 18)."""

from __future__ import annotations

from google.adk.apps import App
from google.adk.models import FallbackModel

from .guardrails import WendlowPolicyPlugin
from .registry import REGISTRY, AgentRecord

# [start:approved-models]
APPROVED_MODELS = {"gemini-3.5-flash", "gemini-3.5-flash-lite"}  # owned by the platform team
# [end:approved-models]


class PlatformError(ValueError):
    """An App that breaks a platform rule; it is refused before it can run."""


def _agents(node) -> list:
    """Every agent in an agent or workflow, including those in route maps."""
    found, todo = [], [node]
    while todo:
        n = todo.pop()
        if hasattr(n, "model") and n not in found:
            found.append(n)
        for edge in getattr(n, "edges", None) or []:
            for item in edge:
                todo += list(item.values()) if isinstance(item, dict) else [item]
        todo += list(getattr(n, "sub_agents", None) or [])
        todo += [t.agent for t in getattr(n, "tools", None) or [] if hasattr(t, "agent")]
    return found


def _model_names(model) -> list[str]:
    models = model.models if isinstance(model, FallbackModel) else [model]
    return [m if isinstance(m, str) else m.model for m in models]


# [start:build-app]
def build_app(
    record: AgentRecord,
    root_agent,
    allowed_tools: dict[str, set[str]],
    plugins: list | None = None,
    **app_settings,
) -> App:
    """The only way to make an App on the platform: checks, then inherited guardrails."""
    if not record.owner:
        raise PlatformError(f"{record.name}: every agent needs a named owner")
    for agent in _agents(root_agent):
        for name in _model_names(agent.model):
            if name not in APPROVED_MODELS:
                raise PlatformError(f"{record.name}: {agent.name} uses unapproved model {name}")
    REGISTRY[record.name] = record  # registered before it can run, not after
    return App(
        name=record.name,
        root_agent=root_agent,
        plugins=[WendlowPolicyPlugin(allowed_tools), *(plugins or [])],  # policy always first
        **app_settings,
    )


# [end:build-app]
