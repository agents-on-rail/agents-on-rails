"""Chapter 9 exercise: list the customer's files, and ignore photos too small to show anything."""

from google.adk.tools.tool_context import ToolContext

from wendlow_support.tools import PHOTO_TYPES

MIN_PHOTO_BYTES = 1024


async def list_my_files(tool_context: ToolContext) -> dict:
    """List the files the customer has uploaded in this conversation.

    Use this when the customer asks which photos or documents you have received.

    Returns:
        A dict with "status" and "files": a list of {"name", "type"}.
    """
    files = []
    for name in await tool_context.list_artifacts():
        part = await tool_context.load_artifact(name)
        if part and part.inline_data:
            files.append({"name": name, "type": part.inline_data.mime_type})
    return {"status": "found" if files else "none", "files": files}


async def has_usable_photo(tool_context: ToolContext) -> bool:
    """Like _has_photo, but a photo must be at least 1 KB."""
    for name in await tool_context.list_artifacts():
        part = await tool_context.load_artifact(name)
        data = part.inline_data if part else None
        if data and data.mime_type in PHOTO_TYPES and len(data.data or b"") >= MIN_PHOTO_BYTES:
            return True
    return False
