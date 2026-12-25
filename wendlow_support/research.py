"""Chapter 3: grounding with Google Search, kept apart from the support bot.

Google Search is a built-in tool. By default, ADK's documentation says it must be the
only tool in its agent, so it lives in its own agent and is offered to others as a tool.
The support bot does not use it: Wendlow Home's answers must come from Wendlow Home's data.
"""

from google.adk import Agent
from google.adk.tools import google_search
from google.adk.tools.agent_tool import AgentTool

from .models import standard_model

# [start:search-agent]
web_research = Agent(
    name="web_research",
    model=standard_model,
    description="Answers questions about public, current information by searching the web.",
    instruction="Answer briefly from the search results and name your sources.",
    tools=[google_search],
)

# Without the second argument, the calling agent gets the answer but not its sources.
web_research_tool = AgentTool(agent=web_research, propagate_grounding_metadata=True)
# [end:search-agent]
