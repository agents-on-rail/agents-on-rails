"""How every agent on the platform calls Gemini: retries and a time limit (Chapters 12, 18)."""

from google.genai import types

RETRIES = types.HttpRetryOptions(attempts=3, initial_delay=1)  # in seconds
LIMIT = types.HttpOptions(timeout=180_000)  # milliseconds: 3 minutes
SETTINGS = {"retry_options": RETRIES, "client_kwargs": {"http_options": LIMIT}}
