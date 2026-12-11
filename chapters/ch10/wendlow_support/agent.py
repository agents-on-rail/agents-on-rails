"""Wendlow Home's support bot.

Chapter 9: the workflow, wrapped in an App so that customers' uploads are saved as artifacts.
"""

from google.adk import Workflow
from google.adk.apps import App
from google.adk.plugins.save_files_as_artifacts_plugin import SaveFilesAsArtifactsPlugin
from google.adk.workflow import DEFAULT_ROUTE

from .agents import classifier, general_agent, refund_agent, technical_agent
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
        (refund_agent, log_ticket),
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
)
# [end:app]
