"""Serve the stock agent over A2A (Chapter 18).

Run:  uvicorn wendlow_stock.a2a_server:a2a_app --host localhost --port 8001
Card: http://localhost:8001/.well-known/agent-card.json
Needs: pip install "google-adk[a2a]==2.16.0"
"""

# [start:expose]
from google.adk import Runner
from google.adk.a2a.utils.agent_to_a2a import to_a2a
from google.adk.artifacts import InMemoryArtifactService
from google.adk.memory import InMemoryMemoryService
from google.adk.sessions import InMemorySessionService

from .agent import app

runner = Runner(  # the App, so the platform's guardrails apply to A2A callers too
    app=app,
    session_service=InMemorySessionService(),
    artifact_service=InMemoryArtifactService(),
    memory_service=InMemoryMemoryService(),
)
a2a_app = to_a2a(app.root_agent, port=8001, runner=runner)
# [end:expose]
