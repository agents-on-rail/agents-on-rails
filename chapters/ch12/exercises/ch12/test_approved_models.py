"""Chapter 12 exercise: fail the build if any agent uses a model that is not approved."""

from datetime import date

from google.adk import Workflow
from google.adk.models import FallbackModel

from wendlow_support.agent import root_agent
from wendlow_support.agents import calculator

# Wendlow Home's approved models, with the date each must be replaced by.
# Fill the dates in from Google's model versions page when you adopt a model.
APPROVED = {
    "gemini-3.5-flash": date(2027, 6, 30),
    "gemini-3.5-flash-lite": date(2027, 6, 30),
}


def agents_in(node):
    """Every agent in the workflow, including agents offered as tools."""
    found = []
    children = []
    for edge in node.edges if isinstance(node, Workflow) else [[node]]:
        for item in edge:
            children += list(item.values()) if isinstance(item, dict) else [item]
    for child in children:
        if hasattr(child, "model") and child not in found:
            found.append(child)
    return found + [calculator]  # offered as a tool, so not on the graph


def model_names(model):
    models = model.models if isinstance(model, FallbackModel) else [model]
    return [m if isinstance(m, str) else m.model for m in models]


def test_every_model_is_approved_and_not_past_its_date():
    assert len(agents_in(root_agent)) == 5  # classifier, three specialists, calculator
    for agent in agents_in(root_agent):
        for name in model_names(agent.model):
            assert name in APPROVED, f"{agent.name} uses unapproved model {name}"
            assert APPROVED[name] > date.today(), f"{name} is due for replacement"
