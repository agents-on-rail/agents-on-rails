"""Wendlow Home's support bot.

Chapter 9: the workflow, wrapped in an App so that customers' uploads are saved as artifacts.
Chapter 14: refunds the guard stopped wait for a supervisor's decision.
Chapter 13: the App also summarises long conversations and can resume interrupted runs.
"""

from google.adk import Workflow
from google.adk.apps import App
from google.adk.apps.app import EventsCompactionConfig, ResumabilityConfig
from google.adk.apps.llm_event_summarizer import LlmEventSummarizer
from google.adk.plugins.save_files_as_artifacts_plugin import SaveFilesAsArtifactsPlugin
from google.adk.workflow import DEFAULT_ROUTE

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

# [start:app]
app = App(
    name="wendlow_support",
    root_agent=root_agent,
    plugins=[SaveFilesAsArtifactsPlugin()],  # uploads become artifacts the tools can read
    # [start:app-settings]
    events_compaction_config=EventsCompactionConfig(
        compaction_interval=5,  # every 5 customer messages, summarise the older ones
        overlap_size=1,  # keep one summarised exchange in the next summary, for continuity
        summarizer=LlmEventSummarizer(llm=fast_model),  # the root is a workflow: name a model
    ),
    resumability_config=ResumabilityConfig(is_resumable=True),  # resume a run that stopped
    # [end:app-settings]
)
# [end:app]
