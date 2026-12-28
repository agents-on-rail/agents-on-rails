"""Chapter 12 exercise: fail the build if any agent uses a model that is not approved."""

from datetime import date

from google.adk.models import FallbackModel

from wendlow_support.agent import root_agent

# Wendlow Home's approved models, with the date each must be replaced by: well
# before Google retires it. On that date this test starts to fail, on purpose.
APPROVED = {
    "gemini-3.8-flash": date(2027, 6, 30),
    "gemini-3.5-flash-lite": date(2027, 6, 30),
}


def agents_in(workflow):
    """Every agent in the workflow, including agents offered to others as tools."""
    found, to_check = [], []
    for edge in workflow.edges:
        for step in edge:  # "START", a function, an agent, or a dict of routes
            to_check += step.values() if isinstance(step, dict) else [step]
    while to_check:
        step = to_check.pop(0)
        if hasattr(step, "model") and step not in found:  # only agents have one
            found.append(step)
            to_check += [tool.agent for tool in step.tools if hasattr(tool, "agent")]
    return found


def model_names(model):
    models = model.models if isinstance(model, FallbackModel) else [model]
    return [m if isinstance(m, str) else m.model for m in models]


def test_finds_every_agent():
    names = {agent.name for agent in agents_in(root_agent)}
    assert names == {
        "classifier",
        "refund_agent",
        "technical_agent",
        "general_agent",
        "calculator",
    }


def test_every_model_is_approved_and_not_past_its_date():
    for agent in agents_in(root_agent):
        for name in model_names(agent.model):
            assert name in APPROVED, f"{agent.name} uses unapproved model {name}"
            due = f"{agent.name} uses {name}, which is due for replacement"
            assert date.today() < APPROVED[name], due
