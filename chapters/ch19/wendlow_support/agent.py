"""Wendlow Home's support bot.

Chapter 9: the workflow, wrapped in an App so that customers' uploads are saved as artifacts.
Chapter 18: built through the platform, which adds the policy plugin.
Chapter 16: one policy plugin guards every agent.
Chapter 14: refunds the guard stopped wait for a supervisor's decision.
Chapter 13: the App also summarizes long conversations and can resume interrupted runs.
"""

import os

from google.adk import Workflow
from google.adk.apps.app import EventsCompactionConfig, ResumabilityConfig
from google.adk.apps.llm_event_summarizer import LlmEventSummarizer
from google.adk.plugins.save_files_as_artifacts_plugin import SaveFilesAsArtifactsPlugin
from google.adk.workflow import DEFAULT_ROUTE

from wendlow_platform import AgentRecord, build_app
from wendlow_platform.guardrails import ALLOWED_TOOLS

from .agents import classifier, general_agent, refund_agent, technical_agent
from .approval import ask_supervisor, settle_refund
from .models import fast_model
from .nodes import identify_customer, log_ticket, route_request

# [start:workflow]
root_agent = Workflow(
    name="wendlow_support",
    edges=[
        (
            "START",
            identify_customer,
            classifier,
            route_request,
            {
                "refund": refund_agent,
                "technical": technical_agent,
                DEFAULT_ROUTE: general_agent,
            },
        ),
        (refund_agent, ask_supervisor, settle_refund, log_ticket),  # Chapter 14
        (technical_agent, log_ticket),
        (general_agent, log_ticket),
    ],
)
# [end:workflow]


# [start:model-armor]
def model_armor() -> list:
    """Model Armor screening, if WENDLOW_MODEL_ARMOR_TEMPLATE names a template."""
    template = os.environ.get("WENDLOW_MODEL_ARMOR_TEMPLATE")
    if not template:
        return []
    from google.adk.integrations.model_armor import ModelArmorConfig, ModelArmorPlugin

    config = ModelArmorConfig(prompt_template_name=template, response_template_name=template)
    return [ModelArmorPlugin(config=config)]


# [end:model-armor]

# [start:app]
app = build_app(
    AgentRecord(
        name="wendlow_support",
        owner="Head of Customer Experience",
        purpose="Answers customers' questions and handles returns and refunds.",
        risk="high",  # it moves money
        data=("orders", "customer names", "uploaded photos", "conversations"),
        actions=("refunds", "tickets"),
        status="live",
    ),
    root_agent,
    allowed_tools=ALLOWED_TOOLS,  # this App's allow list (Chapter 16)
    plugins=[
        SaveFilesAsArtifactsPlugin(),  # uploads become artifacts the tools can read
        *model_armor(),  # Chapter 16: Google Cloud's screening, when a template is configured
    ],
    # [start:app-settings]
    events_compaction_config=EventsCompactionConfig(
        compaction_interval=5,  # every 5 customer messages, summarize the older ones
        overlap_size=1,  # keep one summarized exchange in the next summary, for continuity
        summarizer=LlmEventSummarizer(llm=fast_model),  # the root is a workflow: name a model
    ),
    resumability_config=ResumabilityConfig(is_resumable=True),  # resume a run that stopped
    # [end:app-settings]
)
# [end:app]
