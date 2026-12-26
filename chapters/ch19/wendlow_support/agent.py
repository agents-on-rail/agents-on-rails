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
from google.adk.workflow import DEFAULT_ROUTE

from wendlow_platform import AgentRecord, build_app
from wendlow_platform.guardrails import ALLOWED_TOOLS, INTERNAL_AGENTS, SAFE_REPLY

from .agents import classifier, general_agent, refund_agent, technical_agent
from .approval import ask_supervisor, settle_refund
from .models import fast_model
from .nodes import identify_customer, log_ticket, route_request
from .summaries import SafeSummarizer
from .uploads import SaveUploads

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
    """Model Armor, if WENDLOW_MODEL_ARMOR_TEMPLATE names a template."""
    template = os.environ.get("WENDLOW_MODEL_ARMOR_TEMPLATE")
    if not template:
        return []
    from google.adk.integrations.model_armor import (
        ModelArmorConfig,
        ModelArmorPlugin,
    )

    class Armor(ModelArmorPlugin):
        """The classifier is left out: it must answer with a category."""

        async def before_model_callback(self, **call):
            if call["callback_context"].agent_name != "classifier":
                return await super().before_model_callback(**call)

        async def after_model_callback(self, **call):
            if call["callback_context"].agent_name != "classifier":
                return await super().after_model_callback(**call)

    config = ModelArmorConfig(
        prompt_template_name=template,
        response_template_name=template,
    )
    return [Armor(config=config)]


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
    internal_agents=INTERNAL_AGENTS,  # customers never read what these write
    safe_reply=SAFE_REPLY,
    plugins=[
        SaveUploads(),  # uploads become artifacts the tools can read
        *model_armor(),  # Chapter 16: Google Cloud's screening, if configured
    ],
    # [start:app-settings]
    events_compaction_config=EventsCompactionConfig(
        # After every 5 customer messages, summarize them, and the one before.
        compaction_interval=5,
        overlap_size=1,
        # The root is a workflow, which has no model of its own: name one.
        summarizer=SafeSummarizer(llm=fast_model),
    ),
    # A run that was stopped can be finished later (Section 13.5).
    resumability_config=ResumabilityConfig(is_resumable=True),
    # [end:app-settings]
)
# [end:app]
