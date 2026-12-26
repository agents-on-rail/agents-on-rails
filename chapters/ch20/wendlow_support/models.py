"""Which model each agent uses, in one place, with pinned versions (Chapter 12)."""

from google.adk.models import FallbackModel, Gemini

from wendlow_platform.models import SETTINGS  # the retries and the time limit

# [start:models]
# Pinned names, unlike "gemini-flash-latest", which moves to a newer model.
# Change one only when your evaluations pass with the new one (Chapter 15).
FAST = "gemini-3.5-flash-lite"  # one quick decision, or a backup
STANDARD = "gemini-3.8-flash"  # conversations with tools

fast_model = Gemini(model=FAST, **SETTINGS)
standard_model = Gemini(model=STANDARD, **SETTINGS)
# [end:models]

# [start:fallback]
# When the first model is busy or down, the second one answers.
# Every message needs the classifier: its backup is the better model.
classifier_model = FallbackModel(models=[fast_model, standard_model])
# The general agent's backup is weaker, which beats no answer at all.
# Never do that for the refund agent, which moves money.
general_model = FallbackModel(models=[standard_model, fast_model])
# [end:fallback]
