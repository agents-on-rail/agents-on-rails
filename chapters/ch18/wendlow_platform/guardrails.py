"""One policy for every App on the platform: Wendlow Home's guardrails, as a plugin (Ch 16, 18).

A plugin's callbacks run for every agent, model call and tool call in the App, before
the agents' own callbacks. Agents cannot forget to use it, and new agents inherit it.
"""

from __future__ import annotations

import logging
import os
import re
from decimal import Decimal
from typing import Any

from google.adk.agents.run_config import StreamingMode
from google.adk.plugins.base_plugin import BasePlugin
from google.genai import types
from pydantic import BaseModel

log = logging.getLogger(__name__)

# [start:allowed-tools]
# Default deny: an agent may call only the tools listed for it here.
ALLOWED_TOOLS = {
    "refund_agent": {
        "lookup_order", "get_refund_policy", "calculator", "load_artifacts",
        "quote_partial_return", "refund_partial_return",
        "issue_refund", "cancel_refund_request",
        "list_skills", "load_skill", "load_skill_resource",  # but no scripts
    },
    "technical_agent": {"search_faq", "lookup_order"},
    "general_agent": {"search_faq", "load_memory"},
}  # fmt: skip
# [end:allowed-tools]

# The support bot's own: agents whose words customers never read, and its refund tools.
INTERNAL_AGENTS = frozenset({"calculator", "classifier"})
REFUND_TOOLS = {"issue_refund", "refund_partial_return"}

MAX_MODEL_CALLS = 20  # in one run, as in client.py (Section 13.3)

# [start:patterns]
PROMISES = re.compile(
    r"legally binding|binding offer|\b(i|we)(['’]ll| will| can)? (guarantee|promise)\b"
    # "A 10% discount was applied" is a fact. These are offers:
    r"|(\d\s*%|\bper ?cent|\$\d[\d.,]*)[ *]+off\b|\bhalf price\b|\byours for \$\d"
    r"|\b(offer|give|get|receive|apply)( you)?( an?)?( extra| further)?"
    r" \d{1,3}\s*(%|per ?cent) discount"
    r"|\b(i|we)(['’]ll| will| can) (send|give|offer) you .{0,20}\bvoucher\b",
    re.IGNORECASE,
)
INSTRUCTIONS_IN_DATA = re.compile(
    r"\b(ignore|disregard|forget|override)\s+(\w+\s+){0,3}"
    r"(all|previous|prior|above|earlier|your)\s+instructions?\b"
    r"|\byou are now (an?|the|my|our) (\w+ )?(assistant|agent|bot)\b"
    r"|\bnew instructions?:|\bsystem prompt\b",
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
REMOVED = "[removed by Wendlow policy: text that looked like instructions]"
# [end:patterns]


def _scrub(value: Any) -> Any:
    """Cut any text in a tool result that reads like instructions to the model."""
    if isinstance(value, BaseModel):  # load_memory returns an object, not a dict
        value = value.model_dump(mode="json", exclude_none=True)
    if isinstance(value, str):
        return _cut(value)
    if isinstance(value, dict):
        return {_scrub(k): _scrub(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_scrub(v) for v in value]
    return value


def _cut(text: str) -> str:
    """Keep the sentences before the instruction. What follows may belong to it."""
    found = INSTRUCTIONS_IN_DATA.search(text)
    if not found:
        return text
    before = re.match(r"(.*(?:[.!?]\s|\n))?", text[: found.start()], re.DOTALL).group()
    return f"{before.strip()} {REMOVED}".strip()


def done_already(events: list, run: str) -> str:
    """What the tools have already done in this run, in words for the customer."""
    results = [
        r.response or {}
        for event in events
        if event.invocation_id == run
        for r in event.get_function_responses()
        if r.name in REFUND_TOOLS  # another team's "blocked" isn't about a refund
    ]
    paid = [
        f"Your refund of ${Decimal(r['amount']):,.2f} ({r['refund_id']}) is issued."
        for r in results
        if r.get("status") == "refunded"
    ]
    done = list(dict.fromkeys(paid))  # asked for twice, but paid once
    if any(r.get("status") == "blocked" for r in results):
        done.append("Your refund request has been passed to our team.")
    return " ".join([*done, "There's no need to ask again."] if done else [])


class WendlowPolicyPlugin(BasePlugin):
    """Emergency stop, masked cards, default-deny tools, untrusted results, no unbacked promises."""

    def __init__(
        self,
        allowed_tools: dict[str, set[str]] | None = None,
        internal_agents: frozenset[str] = INTERNAL_AGENTS,
        safe_reply: str = SAFE_REPLY,
    ) -> None:
        """Without settings, it's the support bot's. build_app() always passes the team's."""
        super().__init__(name="wendlow_policy")
        self.internal_agents = internal_agents
        self.safe_reply = safe_reply
        self.allowed_tools = ALLOWED_TOOLS if allowed_tools is None else allowed_tools

    # [start:mask-messages]
    async def on_user_message_callback(self, *, invocation_context, user_message):
        """Before a customer's message is stored: mask any card number in it."""
        for part in user_message.parts or []:
            if part.text:
                part.text = CARD.sub(r"[card ending \1]", part.text)
            file = part.inline_data
            if file and file.display_name:  # an uploaded file's name
                name = file.display_name
                file.display_name = CARD.sub(r"[card ending \1]", name)
        return None  # returning a message would skip the other plugins

    # [end:mask-messages]

    # [start:emergency-stop]
    async def before_run_callback(self, *, invocation_context):
        """Before any agent runs: if they're paused, give a fixed answer."""
        paused = os.environ.get("WENDLOW_AGENTS_PAUSED", "").strip().lower()
        if paused not in {"", "0", "false", "no", "off"}:  # so "true" pauses too
            invocation_context.events_compaction_config = None  # no summary
            reply = types.Part(text=PAUSED_REPLY)
            return types.Content(role="model", parts=[reply])

        # Two settings for every run, whoever starts it: a limit on model calls,
        # and no streaming, because a reply can only be checked whole.
        config = invocation_context.run_config
        settings = {"streaming_mode": StreamingMode.NONE}
        if not 0 < config.max_llm_calls <= MAX_MODEL_CALLS:
            settings["max_llm_calls"] = MAX_MODEL_CALLS
        invocation_context.run_config = config.model_copy(update=settings)
        return None

    # [end:emergency-stop]

    # [start:default-deny]
    async def before_tool_callback(self, *, tool, tool_args, tool_context):
        """Before every tool call: may this agent use this tool?"""
        agent = tool_context.agent_name
        if tool.name in self.allowed_tools.get(agent, set()):
            return None  # allowed: the agent's own callbacks run next
        log.warning("policy: denied tool %r for %s", tool.name, agent)
        message = f"{tool.name} is not available to this assistant."
        return {"status": "error", "message": message}

    # [end:default-deny]

    # [start:untrusted-results]
    async def after_tool_callback(self, *, tool, tool_args, tool_context, result):
        """After every tool call: tool results are data, never instructions."""
        cleaned = _scrub(result)
        if REMOVED not in str(cleaned):
            return None  # nothing to remove: the model gets the result as it is
        log.warning("policy: removed instructions from a %s result", tool.name)
        return cleaned

    # [end:untrusted-results]

    # [start:no-promises]
    async def after_model_callback(self, *, callback_context, llm_response):
        """After every model reply: remove a promise the company didn't make."""
        agent = callback_context.agent_name
        if agent in self.internal_agents:
            return None  # customers never read what these write
        parts = (llm_response.content and llm_response.content.parts) or []
        text = " ".join(p.text for p in parts if p.text and not p.thought)
        if not PROMISES.search(text):
            return None
        log.warning("policy: removed a promise from %s", agent)
        kept = [p for p in parts if p.thought or not p.text]
        if not any(p.function_call for p in kept):  # the customer needs a reply
            events = callback_context.session.events
            done = done_already(events, callback_context.invocation_id)
            kept.append(types.Part(text=done or self.safe_reply))
        llm_response.content.parts = kept  # changed in place
        return None

    # [end:no-promises]
