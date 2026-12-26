"""Test helpers: a scripted model, so tests run the real ADK machinery with no API key.

ScriptedLlm replays a list of replies in order. Each reply is either text, or a
(tool_name, arguments) pair that makes the agent call a tool, or a whole Content.
"""

from __future__ import annotations

from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_response import LlmResponse
from google.genai import types

JPEG = b"\xff\xd8\xff" + b"x" * 2000  # starts the way a real JPEG does


class ScriptedLlm(BaseLlm):
    model: str = "scripted"
    replies: list = []
    requests: list = []

    async def generate_content_async(self, llm_request, stream=False):
        self.requests.append(llm_request)
        if not self.replies:
            raise AssertionError("the scripted model ran out of replies")
        reply = self.replies.pop(0)
        if isinstance(reply, types.Content):  # several parts, such as a thought and a reply
            yield LlmResponse(content=reply)
            return
        if isinstance(reply, str):
            part = types.Part(text=reply)
        else:
            name, args = reply
            part = types.Part(function_call=types.FunctionCall(name=name, args=args))
        yield LlmResponse(content=types.Content(role="model", parts=[part]))


def user_message(text: str) -> types.Content:
    return types.Content(role="user", parts=[types.Part(text=text)])


class UnavailableLlm(BaseLlm):
    """A model whose service is down: every call fails with the given HTTP status."""

    model: str = "unavailable"
    status: int = 503
    calls: int = 0

    async def generate_content_async(self, llm_request, stream=False):
        from google.genai.errors import APIError

        self.calls += 1
        raise APIError(self.status, {"error": {"message": "unavailable", "status": "UNAVAILABLE"}})
        yield  # makes this an async generator
