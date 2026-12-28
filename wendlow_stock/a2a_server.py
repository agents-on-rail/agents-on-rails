"""Serve the stock agent over A2A (Chapter 18).

Run:  uvicorn wendlow_stock.a2a_server:a2a_app --host localhost --port 8001
Card: http://localhost:8001/.well-known/agent-card.json
Address: WENDLOW_STOCK_URL, if other computers call it
Needs: pip install "google-adk[a2a]==2.16.0"
"""

# [start:expose]
import os
from urllib.parse import urlsplit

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
# The address on the agent card. Callers refuse a card from any other address.
address = urlsplit(os.environ.get("WENDLOW_STOCK_URL", "http://localhost:8001"))
a2a_app = to_a2a(
    app.root_agent,
    protocol=address.scheme,
    host=address.hostname,
    port=address.port or (443 if address.scheme == "https" else 80),
    runner=runner,
)
# [end:expose]
