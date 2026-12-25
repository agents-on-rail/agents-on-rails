"""Test helpers: a scripted model, so tests run the real ADK machinery with no API key.

ScriptedLlm replays a list of replies in order. Each reply is either text, or a
(tool_name, arguments) pair that makes the agent call a tool.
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
        if isinstance(reply, str):
            part = types.Part(text=reply)
        else:
            name, args = reply
            part = types.Part(function_call=types.FunctionCall(name=name, args=args))
        yield LlmResponse(content=types.Content(role="model", parts=[part]))


def user_message(text: str) -> types.Content:
    return types.Content(role="user", parts=[types.Part(text=text)])
