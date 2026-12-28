"""Files that customers send: safe names, true labels, and storage that may be down (Chapter 9)."""

from __future__ import annotations

import asyncio
import logging
import re

from google.adk.plugins.save_files_as_artifacts_plugin import SaveFilesAsArtifactsPlugin
from google.adk.tools.load_artifacts_tool import LoadArtifactsTool
from google.genai import types

from .archive import WAIT_SECONDS

log = logging.getLogger(__name__)
TICKET_COPY = re.compile(r"T-\d+\.txt")
NOT_OPENED = {
    "status": "error",
    "message": "Uploaded files can't be opened right now. Say so, and offer to pass it on.",
}
HEIC_BRANDS = (b"heic", b"heix", b"hevc", b"heim", b"heis", b"mif1", b"msf1")


# [start:photo-type]
def photo_type(data: bytes | None) -> str | None:
    """The kind of photo a file really is, from its first bytes, or None if it isn't one."""
    head = (data or b"")[:12]
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if head[:4] == b"RIFF" and head[8:] == b"WEBP":
        return "image/webp"
    if head[4:8] == b"ftyp" and head[8:] in HEIC_BRANDS:  # iPhone photos
        return "image/heic"
    return None


# [end:photo-type]


def safe_name(name: str | None) -> str | None:
    """The customer chose this name, so keep only what a plain file name needs."""
    name = re.sub(r"[^\w. -]", "_", name or "").strip(" .")  # no "user:", no "../"
    name = name[-80:].strip(" .")  # again: the cut may leave a space in front
    if TICKET_COPY.fullmatch(name):
        return f"upload {name}"  # it must not replace a ticket's copy
    return name or None  # without a name, ADK's plugin makes one up


def checked(part: types.Part) -> types.Part:
    """An uploaded file with a safe name, and a label that says what is really in it."""
    if part.inline_data is None:
        return part
    label = (part.inline_data.mime_type or "").strip()
    kind = photo_type(part.inline_data.data)
    if kind is None and (not label or label.lower().startswith("image/")):
        kind = "application/octet-stream"  # labeled as a picture, or not at all: just bytes
    update = {
        "display_name": safe_name(part.inline_data.display_name),
        "mime_type": kind or label,
    }
    return part.model_copy(update={"inline_data": part.inline_data.model_copy(update=update)})


class SaveUploads(SaveFilesAsArtifactsPlugin):
    """ADK's plugin, with safe names, true labels, a time limit, and no links to the files."""

    def __init__(self):
        super().__init__(attach_file_reference=False)

    async def on_user_message_callback(self, *, invocation_context, user_message):
        parts = [checked(part) for part in user_message.parts or []]
        if not any(part.inline_data for part in parts):
            return None  # no files in this message
        message = types.Content(role=user_message.role, parts=parts)
        try:
            saving = super().on_user_message_callback(
                invocation_context=invocation_context, user_message=message
            )
            saved = await asyncio.wait_for(saving, WAIT_SECONDS)
            return saved or message  # None: nothing was saved, so pass on the checked files
        except Exception as problem:  # answer the customer anyway
            log.warning("upload not saved: %r", problem)
            return message


class LoadUploads(LoadArtifactsTool):
    """ADK's load_artifacts, without the bot's own ticket copies. Never stops the run."""

    def __init__(self):
        super().__init__(
            process_artifact_names=lambda names: [
                name for name in names if not TICKET_COPY.fullmatch(name)
            ]
        )

    async def process_llm_request(self, *, tool_context, llm_request):
        try:
            adding = super().process_llm_request(tool_context=tool_context, llm_request=llm_request)
            await asyncio.wait_for(adding, WAIT_SECONDS)
        except Exception as problem:  # the storage is down: the model answers without files
            log.warning("files can't be listed: %r", problem)

    async def run_async(self, *, args, tool_context):
        try:
            loading = super().run_async(args=args, tool_context=tool_context)
            return await asyncio.wait_for(loading, WAIT_SECONDS)
        except Exception as problem:  # the storage went down since the model saw the list
            log.warning("files can't be opened: %r", problem)
            return dict(NOT_OPENED)


load_uploads = LoadUploads()
