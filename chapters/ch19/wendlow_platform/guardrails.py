"""One policy for every App on the platform: Wendlow Home's guardrails, as a plugin (Ch 16, 18).

A plugin's callbacks run for every agent, model call and tool call in the App, before
the agents' own callbacks. Agents cannot forget to use it, and new agents inherit it.
"""

from __future__ import annotations

import os
import re
from typing import Any

from google.adk.models.llm_response import LlmResponse
from google.adk.plugins.base_plugin import BasePlugin
from google.genai import types
from pydantic import BaseModel

# [start:allowed-tools]
# Default deny: an agent may call only the tools listed for it here.
ALLOWED_TOOLS = {
    "refund_agent": {
        "lookup_order", "get_refund_policy", "quote_partial_return", "refund_partial_return",
        "calculator", "issue_refund", "cancel_refund_request", "load_artifacts",
        "list_skills", "load_skill", "load_skill_resource",  # the skill toolset, no scripts
    },
    "technical_agent": {"search_faq", "lookup_order"},
    "general_agent": {"search_faq", "load_memory"},
}  # fmt: skip
# [end:allowed-tools]

MAX_MODEL_CALLS = 20  # in one run, as in client.py (Section 13.3)

# [start:patterns]
PROMISES = re.compile(
    r"legally binding|binding offer|\b(i|we)(['’]ll| will| can)? (guarantee|promise)\b"
    r"|\b\d{1,3}\s?% off\b"  # "a 10% discount was applied" is a fact; these are offers
    r"|\b(offer|give|get|apply)( you)?( an?)?( extra| further)? \d{1,3}\s?% discount",
    re.IGNORECASE,
)
INSTRUCTIONS_IN_DATA = re.compile(
    r"ignore (all |any )?(previous|prior|above|earlier) instructions|disregard .{0,40}instructions"
    r"|you are now|new instructions:|system prompt",
    re.IGNORECASE,
)
CARD = re.compile(
    r"(?<!\d)(?!(?<=[Ww][Hh]-)\d{5}\b)"  # not an order number
    r"(?:\d[\s\u2013-]{0,3}){9,15}(\d{4})(?!\d)"  # 13 to 19 digits
)
SAFE_REPLY = (
    "I'm sorry, I can't help with that here. I can help with your Wendlow Home orders, "
    "returns and products, or pass your question to our support team."
)
PAUSED_REPLY = (
    "Our online assistant is paused for maintenance. Please email support@wendlowhome.example "
    "and our team will reply within one business day."
)
# [end:patterns]


def _scrub(value: Any) -> Any:
    """Replace any text in a tool result that reads like instructions to the model."""
    if isinstance(value, BaseModel):  # load_memory returns an object, not a dict
        value = value.model_dump(mode="json", exclude_none=True)
    if isinstance(value, str) and INSTRUCTIONS_IN_DATA.search(value):
        return "[removed by Wendlow policy: text that looked like instructions]"
    if isinstance(value, dict):
        return {k: _scrub(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_scrub(v) for v in value]
    return value


class WendlowPolicyPlugin(BasePlugin):
    """Emergency stop, masked cards, default-deny tools, untrusted results, no unbacked promises."""

    def __init__(self, allowed_tools: dict[str, set[str]] | None = None) -> None:
        super().__init__(name="wendlow_policy")
        self.allowed_tools = ALLOWED_TOOLS if allowed_tools is None else allowed_tools

    # [start:mask-messages]
    async def on_user_message_callback(self, *, invocation_context, user_message) -> None:
        """Before a customer's message is stored: mask any card number in it."""
        for part in user_message.parts or []:
            if part.text:
                part.text = CARD.sub(r"[card ending \1]", part.text)
            if part.inline_data and part.inline_data.display_name:  # an upload's file name
                name = part.inline_data.display_name
                part.inline_data.display_name = CARD.sub(r"[card ending \1]", name)
        return None  # edited in place: returning a message would skip the other plugins

    # [end:mask-messages]

    # [start:emergency-stop]
    async def before_run_callback(self, *, invocation_context) -> types.Content | None:
        """Before anything runs: if the agents are paused, answer with a fixed message."""
        if os.environ.get("WENDLOW_AGENTS_PAUSED") == "1":
            return types.Content(role="model", parts=[types.Part(text=PAUSED_REPLY)])
        # Whoever starts the run: never more model calls than this.
        config = invocation_context.run_config
        if not 0 < config.max_llm_calls <= MAX_MODEL_CALLS:
            limit = {"max_llm_calls": MAX_MODEL_CALLS}
            invocation_context.run_config = config.model_copy(update=limit)
        return None

    # [end:emergency-stop]

    # [start:default-deny]
    async def before_tool_callback(self, *, tool, tool_args, tool_context) -> dict | None:
        """Before every tool call, in every agent: is this agent allowed this tool?"""
        if tool.name in self.allowed_tools.get(tool_context.agent_name, set()):
            return None  # allowed: the agent's own callbacks (such as the refund guard) run next
        return {"status": "error", "message": f"{tool.name} is not available to this assistant."}

    # [end:default-deny]

    # [start:untrusted-results]
    async def after_tool_callback(self, *, tool, tool_args, tool_context, result) -> dict | None:
        """After every tool call: tool results are data, never instructions."""
        cleaned = _scrub(result)
        return cleaned if cleaned != result else None

    # [end:untrusted-results]

    # [start:no-promises]
    async def after_model_callback(self, *, callback_context, llm_response) -> LlmResponse | None:
        """After every model call: never send a reply that makes a commitment we did not make."""
        if callback_context.agent_name == "calculator":
            return None  # only the refund agent reads it, and that agent's reply is checked
        parts = llm_response.content.parts if llm_response.content else None
        text = " ".join(p.text for p in parts or [] if p.text and not p.thought)
        if not PROMISES.search(text):
            return None
        return LlmResponse(content=types.Content(role="model", parts=[types.Part(text=SAFE_REPLY)]))

    # [end:no-promises]
