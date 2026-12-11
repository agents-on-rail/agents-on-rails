"""Which model each agent uses, in one place, with pinned versions (Chapter 12)."""

from google.adk.models import FallbackModel, Gemini
from google.genai import types

# [start:models]
# Pinned, stable versions: they do not change under you, unlike "gemini-flash-latest".
# Check Google's current model list, and change a version only after your
# evaluations pass with the new one (Chapter 15).
FAST = "gemini-3.5-flash-lite"  # one quick decision, such as classifying a message
STANDARD = "gemini-3.5-flash"  # conversations with tools

RETRIES = types.HttpRetryOptions(attempts=3, initial_delay=1)  # busy service: try again

fast_model = Gemini(model=FAST, retry_options=RETRIES)
standard_model = Gemini(model=STANDARD, retry_options=RETRIES)
# [end:models]

# [start:fallback]
# If the standard model is unavailable (429 or 5xx after its retries), answer
# with the fast one. Only for agents where a weaker answer beats no answer:
# never for the refund agent, which moves money.
general_model = FallbackModel(models=[standard_model, fast_model])
# [end:fallback]
